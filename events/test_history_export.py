"""Проверки истории и содержимого настоящих XLSX из Django Admin."""
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .models import AuditLog, Event, EventCategory, EventSession, Order, OrderItem, Ticket, Venue


class HistoryExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_superuser(username="editor")
        cls.event = Event.objects.create(
            title="Концерт", slug="concert", description="Программа",
            organizer=cls.editor, category=EventCategory.objects.create(name="Музыка"),
            status=Event.Status.PUBLISHED, age_rating=12,
        )
        cls.start = timezone.make_aware(datetime(2026, 11, 8, 19, 0))
        cls.session = EventSession.objects.create(
            event=cls.event, starts_at=cls.start, ends_at=cls.start + timedelta(hours=2),
            venue=Venue.objects.create(name="Клуб", address="Парк, 1", hall_name="Зал"),
        )
        cls.ticket = Ticket.objects.create(
            session=cls.session, name="Входной", price=Decimal("950.50"), limit_count=1,
        )

    def setUp(self):
        self.client.force_login(self.editor)

    def test_create_update_delete_keep_versions(self):
        event = Event.objects.create(
            title="Премьера", slug="premiere", description="Описание",
            organizer=self.editor, category=self.event.category,
        )
        pk = event.pk
        event.title = "Вторая премьера"
        event.save()
        event.delete()
        versions = Event.history.filter(id=pk).order_by("history_id")
        self.assertEqual(list(versions.values_list("history_type", "title")), [
            ("+", "Премьера"), ("~", "Вторая премьера"), ("-", "Вторая премьера"),
        ])

    def test_price_edit_is_attributed_and_old_version_is_read_only(self):
        url = reverse("admin:events_ticket_change", args=[self.ticket.pk])
        response = self.client.post(url, {
            "session": self.session.pk, "name": self.ticket.name, "price": "999.99",
            "limit_count": 1, "status": "on_sale", "_save": "Сохранить",
        })
        self.assertEqual(response.status_code, 302)
        current, old = self.ticket.history.all()
        self.assertEqual((old.price, current.price), (Decimal("950.50"), Decimal("999.99")))
        self.assertEqual(current.history_user, self.editor)
        self.assertIn("price", current.diff_against(old).changed_fields)
        self.assertTrue(AuditLog.objects.filter(
            object_type="events.ticket", object_id=str(self.ticket.pk),
            action="update", actor=self.editor,
        ).exists())
        version = reverse("admin:events_ticket_simple_history", args=[self.ticket.pk, old.pk])
        listing = self.client.get(reverse("admin:events_ticket_history", args=[self.ticket.pk]))
        self.assertContains(listing, "История изменений")
        self.assertContains(listing, "950,50")
        self.assertContains(listing, "999,99")
        self.assertNotContains(listing, "Deleted")
        self.assertNotContains(listing, "None")
        old_response = self.client.get(version)
        self.assertEqual(old_response.status_code, 200)
        self.assertNotContains(old_response, 'name="price"')
        self.assertContains(old_response, "950,50")
        self.assertEqual(self.client.post(version, {}).status_code, 405)
        self.assertEqual(self.ticket.history.count(), 2)

    def test_history_pages_for_all_three_models(self):
        for obj in (self.event, self.session, self.ticket):
            with self.subTest(model=obj._meta.model_name):
                prefix = "admin:events_" + obj._meta.model_name
                response = self.client.get(reverse(prefix + "_history", args=[obj.pk]))
                self.assertTemplateUsed(response, "simple_history/object_history.html")
                link = reverse(prefix + "_simple_history", args=[obj.pk, obj.history.get().pk])
                self.assertContains(response, link)
                self.assertEqual(self.client.get(link).status_code, 200)

    def test_inline_records_user_and_changed_session_time(self):
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), {
            "title": "Новая программа", "slug": self.event.slug, "description": "Концерт",
            "organizer": self.editor.pk, "category": self.event.category_id, "age_rating": 12,
            "publish_0": "2026-10-20", "publish_1": "12:00", "status": "published",
            "images-TOTAL_FORMS": 0, "images-INITIAL_FORMS": 0,
            "sessions-TOTAL_FORMS": 1, "sessions-INITIAL_FORMS": 1,
            "sessions-0-id": self.session.pk, "sessions-0-venue": self.session.venue_id,
            "sessions-0-starts_at_0": "2026-11-08", "sessions-0-starts_at_1": "20:00",
            "sessions-0-ends_at_0": "2026-11-08", "sessions-0-ends_at_1": "22:00",
            "_save": "Сохранить",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.event.history.first().history_user, self.editor)
        current, old = self.session.history.all()
        self.assertEqual(current.history_user, self.editor)
        self.assertEqual(current.starts_at - old.starts_at, timedelta(hours=1))

    def test_automatic_sellout_and_return_are_recorded(self):
        response = self.client.post(reverse("admin:events_order_add"), {
            "buyer": self.editor.pk, "status": "confirmed",
            "items-TOTAL_FORMS": 1, "items-INITIAL_FORMS": 0,
            "items-0-ticket": self.ticket.pk, "items-0-status": "issued", "_save": "Сохранить",
        })
        self.assertEqual(response.status_code, 302)
        last = self.ticket.history.first()
        self.assertEqual(last.history_user, self.editor)
        self.assertEqual(last.history_change_reason, "Пересчёт остатка билетов")
        item = OrderItem.objects.get()
        item.status = OrderItem.Status.RETURNED
        item.save()
        self.assertEqual(list(self.ticket.history.order_by("history_id").values_list("status", flat=True)),
                         ["on_sale", "sold_out", "on_sale"])

    def test_transaction_rollback_does_not_leave_a_version(self):
        with transaction.atomic():
            self.ticket.price = Decimal("125.00")
            self.ticket.save()
            self.assertEqual(self.ticket.history.count(), 2)
            transaction.set_rollback(True)
        self.assertEqual(self.ticket.history.get().price, Decimal("950.50"))

    def sheet(self, name, **params):
        prefix = "admin:events_" + name
        listing = self.client.get(reverse(prefix + "_changelist"), params)
        self.assertContains(listing, 'class="export_link"')
        self.assertNotContains(listing, 'class="import_link"')
        response = self.client.get(reverse(prefix + "_export"), params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn('.xlsx"', response["Content-Disposition"])
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertTrue(sheet.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(sheet.page_setup.fitToWidth, 1)
        self.assertEqual(sheet.page_setup.fitToHeight, 0)
        self.assertEqual(sheet.print_title_rows, "$1:$1")
        self.assertEqual(sheet.freeze_panes, "B2")
        self.assertEqual(sheet.auto_filter.ref, sheet.dimensions)
        return sheet

    def test_event_export_filter_and_native_values(self):
        Event.objects.create(title="Репетиция", slug="draft", description="Закрыто",
                             organizer=self.editor, category=self.event.category)
        sheet = self.sheet("event", status__exact="published")
        self.assertEqual(sheet.title, "Мероприятия")
        headers, row = list(sheet.values)
        self.assertEqual(headers, ("ID", "Мероприятие", "Категория", "Возраст",
                                   "Публикация (МСК)", "Статус"))
        self.assertEqual(row[:4], (self.event.pk, "Концерт", "Музыка", "12+"))
        self.assertLess(abs(row[4] - timezone.localtime(self.event.publish).replace(tzinfo=None)),
                        timedelta(milliseconds=1))
        self.assertEqual(row[5], "Опубликовано")

    def test_ticket_export_search_price_and_balance(self):
        Ticket.objects.create(session=self.session, name="Другой", price="50", limit_count=10)
        item = OrderItem.objects.create(order=Order.objects.create(buyer=self.editor), ticket=self.ticket)
        sheet = self.sheet("ticket", q="Входной")
        self.assertEqual(sheet.title, "Типы билетов")
        headers, row = list(sheet.values)
        self.assertEqual(headers, ("ID", "Мероприятие", "Сеанс (МСК)", "Площадка", "Тип билета",
                                   "Цена, ₽", "Лимит", "Выдано и использовано", "Осталось", "Статус"))
        self.assertEqual(row, (self.ticket.pk, "Концерт", datetime(2026, 11, 8, 19), "Клуб",
                               "Входной", 950.5, 1, 1, 0, "Распродано"))
        item.status = OrderItem.Status.RETURNED
        item.save()
        self.assertEqual(list(self.sheet("ticket", q="Входной").values)[1][7:], (0, 1, "В продаже"))

    def test_empty_export_has_headers(self):
        self.assertEqual(self.sheet("event", q="НетТакогоНазвания").max_row, 1)

    def test_formula_like_text_remains_literal(self):
        self.event.title = "=1+1"
        self.event.save()
        for name in ("event", "ticket"):
            with self.subTest(model=name):
                cell = self.sheet(name)["B2"]
                self.assertEqual((cell.data_type, cell.value), ("s", "=1+1"))

    def test_staff_must_have_permission_for_each_model(self):
        staff = get_user_model().objects.create_user(username="viewer", is_staff=True)
        self.client.force_login(staff)
        event_url = reverse("admin:events_event_export")
        ticket_url = reverse("admin:events_ticket_export")
        self.assertEqual(self.client.get(event_url).status_code, 403)
        self.assertEqual(self.client.get(ticket_url).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:events_event_history", args=[self.event.pk])).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(
            content_type__app_label="events", codename="view_event",
        ))
        self.assertEqual(self.client.get(event_url).status_code, 200)
        self.assertEqual(self.client.get(ticket_url).status_code, 403)
