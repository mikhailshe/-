from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django import forms
from .forms import RussianPasswordChangeForm, RussianUserChangeForm, RussianUserCreationForm, permission_label
from .models import Role, User


AUDIT_FIELDS = ("created_at", "updated_at", "created_by", "updated_by")


def write_audit(request, obj, action):
    from events.models import AuditLog
    if not isinstance(obj, AuditLog):
        AuditLog.objects.create(actor=request.user, object_type=obj._meta.label_lower, object_id=str(obj.pk), action=action, created_by=request.user, updated_by=request.user)


def save_authors(request, obj, change):
    if not change:
        obj.created_by = request.user
    obj.updated_by = request.user
    if hasattr(obj, "uploaded_by_id") and not change:
        obj.uploaded_by = request.user


def audit_action(obj, previous, change):
    if change and hasattr(obj, "status") and previous and previous.status != obj.status and obj._meta.label_lower == "events.event":
        return {"published": "publish", "sales_stopped": "sales_stop", "cancelled": "cancel"}.get(obj.status, "update")
    return "update" if change else "create"


class AuditAdmin(admin.ModelAdmin):
    readonly_fields = AUDIT_FIELDS
    actions = None
    date_hierarchy = "created_at"

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        error = getattr(request, "_business_error", None)
        if not error:
            return form

        class ErrorForm(form):
            def clean(self):
                cleaned = super().clean()
                raise ValidationError(error)

        return ErrorForm

    def _changeform_view(self, request, object_id, form_url, extra_context):
        try:
            with transaction.atomic():
                return super()._changeform_view(request, object_id, form_url, extra_context)
        except (ValidationError, IntegrityError) as error:
            request._business_error = error.messages if isinstance(error, ValidationError) else ["Связанные данные изменились. Проверьте уникальность и повторите сохранение."]
            return super()._changeform_view(request, object_id, form_url, extra_context)

    def save_model(self, request, obj, form, change):
        previous = type(obj).objects.filter(pk=obj.pk).first() if change else None
        save_authors(request, obj, change)
        super().save_model(request, obj, form, change)
        write_audit(request, obj, audit_action(obj, previous, change))

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            write_audit(request, obj, "delete")
            obj.delete()
        for obj in instances:
            changing = not obj._state.adding
            previous = type(obj).objects.filter(pk=obj.pk).first() if changing else None
            save_authors(request, obj, changing)
            obj.save()
            write_audit(request, obj, audit_action(obj, previous, changing))
        formset.save_m2m()

    def delete_model(self, request, obj):
        write_audit(request, obj, "delete")
        super().delete_model(request, obj)


@admin.register(Role)
class RoleAdmin(AuditAdmin):
    list_display = ("name", "user_count", "updated_at")
    list_display_links = ("name",)
    list_filter = ("name",)
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_user_count=Count("users"))

    @admin.display(description="Пользователей", ordering="_user_count")
    def user_count(self, obj):
        return obj._user_count


@admin.register(User)
class UserAdmin(AuditAdmin, DjangoUserAdmin):
    form = RussianUserChangeForm
    add_form = RussianUserCreationForm
    change_password_form = RussianPasswordChangeForm
    list_display = ("username", "email", "full_name", "role", "is_staff", "is_active")
    list_display_links = ("username",)
    list_filter = ("role", "is_staff", "is_superuser", "is_active", "groups")
    list_select_related = ("role",)
    search_fields = ("username", "full_name", "email", "phone")
    date_hierarchy = "date_joined"
    filter_horizontal = ("groups", "user_permissions")
    fieldsets = (
        ("Учётная запись", {"fields": ("username", "password")}),
        ("Личные сведения", {"fields": ("full_name", "first_name", "last_name", "email", "phone", "role")}),
        ("Права доступа", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Даты", {"fields": ("last_login", "date_joined")}),
        ("История записи", {"fields": AUDIT_FIELDS}),
    )
    add_fieldsets = (("Новый пользователь", {"classes": ("wide",), "fields": ("username", "email", "full_name", "role", "usable_password", "password1", "password2")}),)
    readonly_fields = AUDIT_FIELDS + ("last_login", "date_joined")

    def user_change_password(self, request, id, form_url=""):
        with transaction.atomic():
            response = super().user_change_password(request, id, form_url)
            from django.urls import reverse
            expected_url = reverse("admin:accounts_user_change", args=[id])
            if request.method == "POST" and response.status_code == 302 and response.url == expected_url:
                user = self.get_object(request, id)
                user.updated_by = request.user
                user.save(update_fields=("updated_by", "updated_at"))
                write_audit(request, user, "update")
            return response

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class RussianGroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["permissions"].label_from_instance = permission_label


class SafeGroupAdmin(GroupAdmin):
    form = RussianGroupForm

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


admin.site.unregister(Group)
admin.site.register(Group, SafeGroupAdmin)
admin.site.site_header = "Администрирование мероприятий"
admin.site.site_title = "Мероприятия"
admin.site.index_title = "Управление данными"
