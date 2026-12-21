from datetime import datetime
from decimal import Decimal

from django.contrib import admin
from django.db.models import Count, Min, Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.formats import number_format
from django.utils.html import format_html
from django.views.decorators.http import require_safe
from import_export.admin import ExportMixin
from import_export.formats.base_formats import XLSX
from simple_history.admin import SimpleHistoryAdmin
from simple_history.models import DeletedObject
from simple_history.template_utils import HistoricalRecordContextHelper
from accounts.admin import AUDIT_FIELDS, AuditAdmin
from .forms import EventImageInlineFormSet, OrderItemForm, OrderItemInlineFormSet
from .models import AuditLog, Event, EventCategory, EventImage, EventSession, Order, OrderItem, Ticket, Venue
from .resources import EventResource, TicketResource, format_xlsx, with_active_counts


class HistoryContext(HistoricalRecordContextHelper):
    """Человекочитаемые значения для сравнения двух версий."""

    def prepare_delta_change_value(self, change, value):
        if isinstance(value, DeletedObject):
            if value.pk is None:
                return "не указано"
            return f"удалённая запись № {value.pk}"
        if value is None:
            return "не указано"
        if isinstance(value, datetime):
            return timezone.localtime(value).strftime("%d.%m.%Y %H:%M:%S")
        if isinstance(value, Decimal):
            return number_format(value, decimal_pos=2)
        field = self.model._meta.get_field(change.field)
        if field.choices:
            return dict(field.flatchoices).get(value, value)
        return super().prepare_delta_change_value(change, value)


class HistoryAdmin(SimpleHistoryAdmin, AuditAdmin):
    """Сохраняем AuditLog и разрешаем только просмотр прошлых версий."""

    object_history_list_template = "admin/events/history_list.html"
    object_history_form_template = "admin/events/history_version.html"

    def history_view_title(self, request, obj):
        return f"История изменений — {obj}"

    def history_form_view_title(self, request, obj):
        return f"Сохранённая версия — {obj}"

    def get_historical_record_context_helper(self, request, historical_record):
        return HistoryContext(self.model, historical_record)

    def get_readonly_fields(self, request, obj=None):
        if getattr(request, "showing_history_version", False):
            # В версии показываем только сохранённые поля, без сегодняшних остатков.
            return tuple(field.name for field in self.model._meta.concrete_fields)
        return super().get_readonly_fields(request, obj)

    @method_decorator(require_safe)
    def history_form_view(self, request, object_id, version_id, extra_context=None):
        request.showing_history_version = True
        return super().history_form_view(request, object_id, version_id, extra_context)


class ExcelHistoryAdmin(ExportMixin, HistoryAdmin):
    export_formats = (XLSX,)
    skip_export_form = True

    def has_export_permission(self, request):
        return self.has_view_permission(request) and super().has_export_permission(request)

    def get_export_data(self, file_format, request, queryset, **kwargs):
        content = super().get_export_data(file_format, request, queryset, **kwargs)
        return format_xlsx(content, str(self.opts.verbose_name_plural).capitalize())


class EventImageInline(admin.TabularInline):
    model = EventImage
    formset = EventImageInlineFormSet
    extra = 0
    readonly_fields = AUDIT_FIELDS + ("uploaded_by", "preview")
    fields = ("image", "alt_text", "is_cover", "sort_order", "preview", "storage_key", "uploaded_by") + AUDIT_FIELDS
    fk_name = "event"

    @admin.display(description="Предпросмотр")
    def preview(self, obj):
        return format_html('<img src="{}" alt="{}" width="100" style="max-height:70px;object-fit:cover">', obj.url, obj.alt_text) if obj.url else "—"


class EventSessionInline(admin.TabularInline):
    model = EventSession
    extra = 0
    raw_id_fields = ("venue",)
    readonly_fields = AUDIT_FIELDS
    fields = ("venue", "starts_at", "ends_at") + AUDIT_FIELDS
    fk_name = "event"
    show_change_link = True


class TicketInline(admin.TabularInline):
    model = Ticket
    extra = 0
    readonly_fields = AUDIT_FIELDS
    fields = ("name", "price", "limit_count", "status") + AUDIT_FIELDS
    fk_name = "session"
    show_change_link = True


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    form = OrderItemForm
    formset = OrderItemInlineFormSet
    extra = 0
    can_delete = False
    raw_id_fields = ("ticket",)
    readonly_fields = ("ticket_code", "price", "issued_at") + AUDIT_FIELDS
    fields = ("ticket", "status", "ticket_code", "price", "issued_at") + AUDIT_FIELDS
    fk_name = "order"
    show_change_link = True

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EventCategory)
class EventCategoryAdmin(AuditAdmin):
    list_display = ("name", "event_count", "updated_at")
    list_display_links = ("name",)
    search_fields = ("name",)
    list_filter = ("created_at",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_event_count=Count("events"))

    @admin.display(description="Мероприятий", ordering="_event_count")
    def event_count(self, obj):
        return obj._event_count


@admin.register(Venue)
class VenueAdmin(AuditAdmin):
    list_display = ("name", "address", "hall_name", "session_count")
    list_display_links = ("name",)
    list_filter = ("created_at",)
    search_fields = ("name", "address", "hall_name")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_session_count=Count("sessions"))

    def session_count(self, obj):
        return obj._session_count

    session_count.short_description = "Сеансов"
    session_count.admin_order_field = "_session_count"


@admin.register(Event)
class EventAdmin(ExcelHistoryAdmin):
    resource_classes = [EventResource]
    list_display = ("title", "category", "organizer", "status", "nearest_session", "publish")
    list_display_links = ("title",)
    list_filter = ("status", "category", "age_rating")
    list_select_related = ("category", "organizer")
    search_fields = ("title", "description", "category__name", "organizer__username", "organizer__full_name")
    raw_id_fields = ("organizer",)
    date_hierarchy = "publish"
    ordering = ("status", "-publish")
    show_facets = admin.ShowFacets.ALWAYS
    inlines = (EventImageInline, EventSessionInline)

    def get_prepopulated_fields(self, request, obj=None):
        # Автозаполнение нужно в редакторе, а в старой версии все поля только для чтения.
        if getattr(request, "showing_history_version", False):
            return {}
        return {"slug": ("title",)}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_nearest_session=Min("sessions__starts_at", filter=Q(sessions__starts_at__gte=timezone.now())))

    @admin.display(description="Ближайший сеанс", ordering="_nearest_session")
    def nearest_session(self, obj):
        return obj._nearest_session


@admin.register(EventImage)
class EventImageAdmin(AuditAdmin):
    list_display = ("event", "preview", "alt_text", "is_cover", "sort_order")
    list_display_links = ("event",)
    list_filter = ("is_cover", "created_at")
    list_select_related = ("event",)
    search_fields = ("event__title", "alt_text", "storage_key")
    raw_id_fields = ("event",)
    readonly_fields = AUDIT_FIELDS + ("uploaded_by", "preview")

    @admin.display(description="Изображение")
    def preview(self, obj):
        return format_html('<img src="{}" alt="{}" width="100" style="max-height:70px;object-fit:cover">', obj.url, obj.alt_text) if obj.url else "—"


@admin.register(EventSession)
class EventSessionAdmin(HistoryAdmin):
    list_display = ("event", "venue", "starts_at", "ends_at", "duration")
    list_display_links = ("event",)
    list_filter = ("venue", "starts_at")
    list_select_related = ("event", "venue")
    search_fields = ("event__title", "venue__name", "venue__address")
    raw_id_fields = ("event", "venue")
    date_hierarchy = "starts_at"
    inlines = (TicketInline,)

    @admin.display(description="Длительность, мин.")
    def duration(self, obj):
        return int((obj.ends_at - obj.starts_at).total_seconds() / 60)


@admin.register(Ticket)
class TicketAdmin(ExcelHistoryAdmin):
    resource_classes = [TicketResource]
    list_display = ("name", "session", "price", "limit_count", "active_count", "available_count", "status")
    list_display_links = ("name",)
    list_filter = ("status", "session__venue")
    list_select_related = ("session__event", "session__venue")
    search_fields = ("name", "session__event__title", "session__venue__name")
    raw_id_fields = ("session",)
    readonly_fields = AUDIT_FIELDS + ("active_count", "available_count")

    def get_queryset(self, request):
        return with_active_counts(super().get_queryset(request))

    @admin.display(description="Выдано и использовано", ordering="_active_count")
    def active_count(self, obj):
        return obj._active_count if hasattr(obj, "_active_count") else obj.sold_count

    @admin.display(description="Осталось")
    def available_count(self, obj):
        return max(0, obj.limit_count - self.active_count(obj))


@admin.register(Order)
class OrderAdmin(AuditAdmin):
    list_display = ("id", "buyer", "status", "total_amount", "item_count", "expires_at")
    list_display_links = ("id",)
    list_filter = ("status", "created_at")
    list_select_related = ("buyer",)
    search_fields = ("=id", "buyer__username", "buyer__full_name")
    raw_id_fields = ("buyer",)
    readonly_fields = AUDIT_FIELDS + ("total_amount",)
    exclude = ("tickets",)
    inlines = (OrderItemInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_item_count=Count("items"))

    @admin.display(description="Позиций", ordering="_item_count")
    def item_count(self, obj):
        return obj._item_count


@admin.register(OrderItem)
class OrderItemAdmin(AuditAdmin):
    form = OrderItemForm
    list_display = ("ticket_code", "order", "ticket", "price", "status", "issued_at")
    list_display_links = ("ticket_code",)
    list_filter = ("status", "issued_at")
    list_select_related = ("order__buyer", "ticket__session__event", "ticket__session__venue")
    search_fields = ("ticket_code", "=order__id", "order__buyer__username", "ticket__session__event__title")
    raw_id_fields = ("order", "ticket")
    readonly_fields = AUDIT_FIELDS + ("ticket_code", "price", "issued_at")
    date_hierarchy = "issued_at"

    def get_readonly_fields(self, request, obj=None):
        return self.readonly_fields + (("order", "ticket") if obj else ())

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "object_type", "object_id", "actor", "created_at")
    list_display_links = ("created_at",)
    list_filter = ("action", "object_type")
    list_select_related = ("actor",)
    search_fields = ("object_id", "actor__username")
    date_hierarchy = "created_at"
    readonly_fields = ("id", "actor", "object_type", "object_id", "action") + AUDIT_FIELDS
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
