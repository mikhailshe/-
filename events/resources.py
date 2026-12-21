"""Явный состав двух выгрузок из административной панели."""
from io import BytesIO

from django.db.models import Count, Q
from import_export import fields, resources, widgets
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .models import Event, OrderItem, Ticket


def with_active_counts(queryset):
    """Тот же подсчёт для списка и XLSX, без запроса на каждую строку."""
    return queryset.annotate(
        _active_count=Count("items", filter=Q(items__status__in=OrderItem.ACTIVE_STATUSES))
    )


class EventResource(resources.ModelResource):
    id = fields.Field(attribute="pk", column_name="ID", widget=widgets.IntegerWidget())
    title = fields.Field(attribute="title", column_name="Мероприятие")
    category = fields.Field(attribute="category__name", column_name="Категория")
    age_rating = fields.Field(attribute="get_age_rating_display", column_name="Возраст")
    publish = fields.Field(
        attribute="publish", column_name="Публикация (МСК)", widget=widgets.DateTimeWidget()
    )
    status = fields.Field(attribute="get_status_display", column_name="Статус")

    class Meta:
        model = Event
        fields = ("id", "title", "category", "age_rating", "publish", "status")
        export_order = fields

    def filter_export(self, queryset, **kwargs):
        return queryset.select_related("category")


class TicketResource(resources.ModelResource):
    id = fields.Field(attribute="pk", column_name="ID", widget=widgets.IntegerWidget())
    event = fields.Field(attribute="session__event__title", column_name="Мероприятие")
    starts_at = fields.Field(
        attribute="session__starts_at", column_name="Сеанс (МСК)", widget=widgets.DateTimeWidget()
    )
    venue = fields.Field(attribute="session__venue__name", column_name="Площадка")
    name = fields.Field(attribute="name", column_name="Тип билета")
    price = fields.Field(attribute="price", column_name="Цена, ₽", widget=widgets.DecimalWidget())
    limit_count = fields.Field(
        attribute="limit_count", column_name="Лимит", widget=widgets.IntegerWidget()
    )
    active = fields.Field(
        attribute="_active_count", column_name="Выдано и использовано", widget=widgets.IntegerWidget()
    )
    remaining = fields.Field(column_name="Осталось")
    status = fields.Field(attribute="get_status_display", column_name="Статус")

    class Meta:
        model = Ticket
        fields = (
            "id", "event", "starts_at", "venue", "name", "price",
            "limit_count", "active", "remaining", "status",
        )
        export_order = fields

    def filter_export(self, queryset, **kwargs):
        return with_active_counts(queryset.select_related("session__event", "session__venue"))

    def dehydrate_remaining(self, ticket):
        return max(0, ticket.limit_count - ticket._active_count)


def format_xlsx(content, title):
    """Оформить файл django-import-export, сохранив числовые типы и даты."""
    book = load_workbook(BytesIO(content))
    sheet = book.active
    sheet.title = title
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    # Печатаем все столбцы рядом, а длинные списки продолжаются вниз.
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:1"
    sheet.page_margins.left = sheet.page_margins.right = 0.3
    sheet.row_dimensions[1].height = 26
    centered = Alignment(horizontal="center", vertical="center")
    money = Alignment(horizontal="right", vertical="center", indent=1)
    header_fill = PatternFill("solid", fgColor="16465B")
    header_font = Font(name="Calibri", bold=True, color="FFFFFF")
    stripe = PatternFill("solid", fgColor="EDF6F7")
    for column in sheet.columns:
        header, *cells = column
        header.font = header_font
        header.fill = header_fill
        center_column = header.value in {
            "ID", "Возраст", "Лимит", "Выдано и использовано", "Осталось",
        } or header.value.endswith("(МСК)")
        header.alignment = centered if center_column else Alignment(vertical="center", horizontal="left")
        width = len(header.value) + 6
        for cell in cells:
            # Пользовательские названия вроде «=1+1» должны остаться текстом.
            if cell.data_type in ("f", "e"):
                cell.data_type = "s"
            if cell.row % 2 == 0:
                cell.fill = stripe
            if center_column:
                cell.alignment = centered
            if cell.is_date:
                cell.number_format = "dd.mm.yyyy hh:mm"
                width = max(width, 22)
            elif header.value == "Цена, ₽":
                cell.alignment = money
                cell.number_format = '#,##0.00'
                width = max(width, 17)
            else:
                width = max(width, len(str(cell.value)) + 4)
            if isinstance(cell.value, str) and len(cell.value) > 44:
                cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.column_dimensions[header.column_letter].width = min(width, 48)
    output = BytesIO()
    book.save(output)
    return output.getvalue()
