from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest import skipUnless
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connection, transaction, IntegrityError
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from .models import AuditLog, Event, EventCategory, EventImage, EventSession, Order, OrderItem, Ticket, Venue


class EventTests(TestCase):
    def setUp(self):
        self.organizer = get_user_model().objects.create_user(username="organizer")
        self.category = EventCategory.objects.create(name="Концерты")
        self.event = Event.objects.create(title="Вечер джаза", slug="jazz", description="Программа концерта", organizer=self.organizer, category=self.category, status=Event.Status.PUBLISHED)
        self.draft = Event.objects.create(title="Черновик", slug="draft", description="Не опубликовано", organizer=self.organizer, category=EventCategory.objects.create(name="Театр"))

    def admin_login(self):
        self.editor = get_user_model().objects.create_superuser(username="editor")
        self.client.force_login(self.editor)

    def event_payload(self, **changes):
        return {"title": "Обновлённый концерт", "slug": self.event.slug, "description": "Новое описание", "organizer": self.organizer.pk, "category": self.category.pk, "age_rating": 12, "publish_0": "2026-10-20", "publish_1": "12:00:00", "status": "published", "images-TOTAL_FORMS": 0, "images-INITIAL_FORMS": 0, "sessions-TOTAL_FORMS": 0, "sessions-INITIAL_FORMS": 0, "_save": "Сохранить", **changes}

    def test_catalog_only_published_and_root_redirect(self):
        self.assertRedirects(self.client.get("/"), reverse("events:event_list"))
        response = self.client.get(reverse("events:event_list"))
        self.assertContains(response, self.event.title)
        self.assertNotContains(response, self.draft.title)
        self.assertEqual(list(response.context["events"]), [self.event])

    def test_category_filter_validates_ids_and_preserves_public_scope(self):
        second_category = EventCategory.objects.create(name="Выставки")
        second = Event.objects.create(title="Выставка", slug="exhibition", description="Учебная выставка", organizer=self.organizer, category=second_category, status=Event.Status.PUBLISHED)
        response = self.client.get(reverse("events:event_list"), {"category": self.category.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["events"]), [self.event])
        self.assertNotContains(response, second.title)
        self.assertNotContains(response, self.draft.title)
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)
        for value in ("9" * 100, "invalid-text", "-1"):
            with self.subTest(category=value):
                response = self.client.get(reverse("events:event_list"), {"category": value})
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, self.draft.title)

    def test_detail_hides_draft_and_missing_event(self):
        response = self.client.get(reverse("events:event_detail", args=[self.event.pk]))
        self.assertContains(response, self.event.description)
        for pk in [self.draft.pk, 99999]:
            self.assertEqual(self.client.get(reverse("events:event_detail", args=[pk])).status_code, 404)

    def test_empty_catalog(self):
        Event.objects.update(status=Event.Status.DRAFT)
        self.assertContains(self.client.get(reverse("events:event_list")), "Пока нет опубликованных мероприятий")

    def test_description_is_escaped(self):
        self.event.description = '<script>alert("test")</script>'
        self.event.save()
        response = self.client.get(reverse("events:event_detail", args=[self.event.pk]))
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, self.event.description)

    def test_organizer_cannot_enter_admin_and_is_protected(self):
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        with self.assertRaises(ProtectedError):
            self.organizer.delete()

    def test_standard_user_admin_add_and_change(self):
        self.admin_login()
        password = get_random_string(24)
        response = self.client.post(reverse("admin:accounts_user_add"), {"username": "new_user", "email": "new@example.test", "usable_password": "true", "password1": password, "password2": password, "_save": "Сохранить"})
        self.assertEqual(response.status_code, 302)
        user = get_user_model().objects.get(username="new_user")
        self.assertTrue(user.check_password(password))
        self.assertEqual(user.role.name, "buyer")
        response = self.client.get(reverse("admin:accounts_user_change", args=[user.pk]))
        self.assertContains(response, "new_user")

    def test_admin_event_edit_changes_catalog(self):
        self.admin_login()
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), self.event_payload())
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(reverse("events:event_list")), "Обновлённый концерт")

    def test_event_inline_authors_audit_and_readonly_tampering(self):
        self.admin_login()
        venue = Venue.objects.create(name="Сцена", address="Учебная улица, 1", hall_name="Зал")
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), self.event_payload(**{
            "created_by": self.organizer.pk, "updated_by": self.organizer.pk,
            "images-TOTAL_FORMS": 1, "images-0-storage_key": "events/img/jazz-evening.webp", "images-0-alt_text": "Музыканты", "images-0-is_cover": "on", "images-0-sort_order": 0, "images-0-uploaded_by": self.organizer.pk,
            "sessions-TOTAL_FORMS": 1, "sessions-0-venue": venue.pk, "sessions-0-starts_at_0": "2026-11-01", "sessions-0-starts_at_1": "18:00:00", "sessions-0-ends_at_0": "2026-11-01", "sessions-0-ends_at_1": "20:00:00",
        }))
        self.assertEqual(response.status_code, 302)
        self.event.refresh_from_db()
        image = self.event.images.get()
        session = self.event.sessions.get()
        self.assertIsNone(self.event.created_by)
        self.assertEqual(self.event.updated_by, self.editor)
        for obj in (image, session):
            self.assertEqual(obj.created_by, self.editor)
            self.assertEqual(obj.updated_by, self.editor)
            self.assertTrue(AuditLog.objects.filter(object_type=obj._meta.label_lower, object_id=str(obj.pk), action="create", actor=self.editor).exists())
        self.assertEqual(image.uploaded_by, self.editor)

    def test_invalid_session_inline_keeps_parent_unchanged(self):
        self.admin_login()
        venue = Venue.objects.create(name="Сцена", address="Учебная улица, 1", hall_name="Зал")
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), self.event_payload(**{"sessions-TOTAL_FORMS": 1, "sessions-0-venue": venue.pk, "sessions-0-starts_at_0": "2026-11-01", "sessions-0-starts_at_1": "20:00:00", "sessions-0-ends_at_0": "2026-11-01", "sessions-0-ends_at_1": "18:00:00"}))
        self.assertContains(response, "Окончание должно быть позже начала")
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Вечер джаза")
        self.assertFalse(self.event.sessions.exists())

    def test_admin_creates_reference_data_event_and_ticket_inline(self):
        self.admin_login()
        for route, payload in (("events_eventcategory", {"name": "Новая категория"}), ("events_venue", {"name": "Новая сцена", "address": "Учебная улица, 2", "hall_name": "Малый зал"})):
            response = self.client.post(reverse("admin:" + route + "_add"), {**payload, "_save": "Сохранить"})
            self.assertEqual(response.status_code, 302)
        category = EventCategory.objects.get(name="Новая категория")
        venue = Venue.objects.get(name="Новая сцена")
        response = self.client.post(reverse("admin:events_event_add"), self.event_payload(title="Новый концерт", slug="new-concert", category=category.pk))
        self.assertEqual(response.status_code, 302)
        event = Event.objects.get(slug="new-concert")
        self.assertEqual(event.created_by, self.editor)
        response = self.client.post(reverse("admin:events_eventsession_add"), {
            "event": event.pk, "venue": venue.pk, "starts_at_0": "2026-11-05", "starts_at_1": "18:00:00", "ends_at_0": "2026-11-05", "ends_at_1": "20:00:00",
            "tickets-TOTAL_FORMS": 1, "tickets-INITIAL_FORMS": 0, "tickets-0-name": "Входной", "tickets-0-price": "1500.00", "tickets-0-limit_count": 10, "tickets-0-status": "on_sale", "_save": "Сохранить",
        })
        self.assertEqual(response.status_code, 302)
        session = event.sessions.get()
        ticket = session.tickets.get()
        for obj in (category, venue, event, session, ticket):
            self.assertEqual(obj.created_by, self.editor)
            self.assertTrue(AuditLog.objects.filter(object_type=obj._meta.label_lower, object_id=str(obj.pk), action="create", actor=self.editor).exists())

    def test_event_transition_has_explicit_audit_action(self):
        self.admin_login()
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), self.event_payload(status="sales_stopped"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(AuditLog.objects.filter(object_type="events.event", object_id=str(self.event.pk), action="sales_stop").exists())


class SalesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="buyer")
        self.category = EventCategory.objects.create(name="Концерты")
        self.event = Event.objects.create(title="Концерт", slug="concert", description="Учебное событие", organizer=self.user, category=self.category, status=Event.Status.PUBLISHED)
        self.venue = Venue.objects.create(name="Сцена", address="Учебная улица, 1", hall_name="Зал")
        self.session = EventSession.objects.create(event=self.event, venue=self.venue, starts_at=timezone.now()+timedelta(days=10), ends_at=timezone.now()+timedelta(days=10,hours=2))
        self.ticket = Ticket.objects.create(session=self.session, name="Входной", price="1200.00", limit_count=1)
        self.order = Order.objects.create(buyer=self.user)

    def issue(self, **kwargs):
        return OrderItem.objects.create(order=self.order, ticket=self.ticket, **kwargs)

    def admin_login(self):
        self.editor = get_user_model().objects.create_superuser(username="editor")
        self.client.force_login(self.editor)

    def test_last_ticket_snapshot_capacity_and_total(self):
        item = self.issue(price=Decimal("1.00"))
        self.order.refresh_from_db()
        self.ticket.refresh_from_db()
        self.assertEqual(item.price, Decimal("1200.00"))
        self.assertEqual(self.order.total_amount, item.price)
        self.assertEqual(self.ticket.status, Ticket.Status.SOLD_OUT)
        self.assertEqual(self.ticket.remaining_count, 0)
        with self.assertRaises(ValidationError):
            self.issue()
        self.assertEqual(OrderItem.objects.count(), 1)
        self.ticket.price = Decimal("3000.00")
        self.ticket.save()
        item.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(item.price, Decimal("1200.00"))
        self.assertEqual(self.order.total_amount, Decimal("1200.00"))

    def test_used_return_reactivate_and_historical_total(self):
        item = self.issue()
        original = (item.ticket_code, item.price, item.issued_at)
        self.event.status = Event.Status.SALES_STOPPED
        self.event.save()
        item.status = OrderItem.Status.USED
        item.save()
        item.status = OrderItem.Status.RETURNED
        item.save()
        self.order.refresh_from_db()
        self.assertEqual(self.order.total_amount, Decimal("1200.00"))
        item.status = OrderItem.Status.ISSUED
        with self.assertRaises(ValidationError):
            item.save()
        self.event.status = Event.Status.PUBLISHED
        self.event.save()
        self.ticket.refresh_from_db()
        self.ticket.status = Ticket.Status.ON_SALE
        self.ticket.save()
        item.save()
        self.assertEqual((item.ticket_code,item.price,item.issued_at),original)

    def test_return_does_not_resume_explicitly_stopped_ticket(self):
        item = self.issue()
        self.ticket.refresh_from_db()
        self.ticket.status = Ticket.Status.SALES_STOPPED
        self.ticket.save()
        item.status = OrderItem.Status.CANCELLED
        item.save()
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.SALES_STOPPED)
        self.assertEqual(self.ticket.remaining_count, 1)

    def test_return_from_sold_out_resumes_published_ticket(self):
        item = self.issue()
        item.status = OrderItem.Status.RETURNED
        item.save()
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.ON_SALE)

    def test_reject_nonpublished_events_stopped_tickets_and_closed_orders(self):
        for status in Event.Status.values:
            if status == Event.Status.PUBLISHED:
                continue
            self.event.status = status
            self.event.save()
            with self.subTest(event_status=status), self.assertRaises(ValidationError):
                self.issue()
        self.event.status = Event.Status.PUBLISHED
        self.event.save()
        for status in (Ticket.Status.SALES_STOPPED, Ticket.Status.SOLD_OUT):
            Ticket.objects.filter(pk=self.ticket.pk).update(status=status)
            with self.subTest(ticket_status=status), self.assertRaises(ValidationError):
                self.issue()
        Ticket.objects.filter(pk=self.ticket.pk).update(status=Ticket.Status.ON_SALE)
        for status in (Order.Status.CANCELLED, Order.Status.EXPIRED):
            self.order.status = status
            self.order.save()
            with self.subTest(order_status=status), self.assertRaises(ValidationError):
                self.issue()
        self.order.status = Order.Status.NEW
        self.order.expires_at = timezone.now()-timedelta(seconds=1)
        self.order.save()
        with self.assertRaises(ValidationError):
            self.issue()

    def test_cannot_reduce_capacity_or_change_issued_snapshot(self):
        item = self.issue()
        self.ticket.limit_count = 0
        with self.assertRaises(ValidationError):
            self.ticket.save()
        for field, value in (("price",Decimal("1.00")),("issued_at",timezone.now()),("order_id",Order.objects.create(buyer=self.user).pk)):
            item.refresh_from_db()
            setattr(item,field,value)
            with self.subTest(field=field), self.assertRaises(ValidationError):
                item.save()
        with self.assertRaises(ValidationError):
            item.delete()

    def test_protect_sales_history(self):
        self.issue()
        for obj in (self.category,self.user,self.venue,self.event,self.session,self.ticket,self.order):
            with self.subTest(model=obj._meta.label_lower), self.assertRaises(ProtectedError):
                obj.delete()

    def test_dates_prices_and_image_keys(self):
        self.session.ends_at = self.session.starts_at
        with self.assertRaises(ValidationError):
            self.session.save()
        self.ticket.price = Decimal("-1.00")
        with self.assertRaises(ValidationError):
            self.ticket.save()
        for key in ("../secret.png","/tmp/image.png","https://example.com/x.jpg","events\\image.png","image.svg","image.py"):
            image = EventImage(event=self.event,storage_key=key,alt_text="Описание")
            with self.subTest(key=key), self.assertRaises(ValidationError):
                image.save()
            self.assertEqual(image.url,"")
        EventImage.objects.create(event=self.event,storage_key="events/img/jazz-evening.webp",alt_text="Описание",is_cover=True)
        with self.assertRaises(ValidationError):
            EventImage.objects.create(event=self.event,storage_key="events/img/jazz-evening.webp",alt_text="Вторая обложка",is_cover=True)
        with self.assertRaises(ValidationError):
            EventImage.objects.create(event=self.event,storage_key="events/img/jazz-evening.webp",alt_text="")

    def test_database_constraints(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            EventSession.objects.filter(pk=self.session.pk).update(ends_at=self.session.starts_at)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.filter(pk=self.ticket.pk).update(price=-1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.filter(pk=self.ticket.pk).update(limit_count=-1)

    def test_all_eleven_admin_models_open_and_audit_is_readonly(self):
        self.admin_login()
        item = self.issue()
        log = AuditLog.objects.create(actor=self.editor,object_type="events.order",object_id=str(self.order.pk),action="create")
        objects = [self.user.role,self.user,self.category,self.venue,self.event,EventImage.objects.create(event=self.event,storage_key="events/img/jazz-evening.webp",alt_text="Описание"),self.session,self.ticket,self.order,item,log]
        self.assertEqual(len(objects),11)
        for obj in objects:
            prefix=f"admin:{obj._meta.app_label}_{obj._meta.model_name}"
            for name,args in (("changelist",[]),("change",[obj.pk])):
                with self.subTest(model=obj._meta.label_lower,page=name):
                    self.assertEqual(self.client.get(reverse(prefix+"_"+name,args=args)).status_code,200)
            if not isinstance(obj,AuditLog):
                with self.subTest(model=obj._meta.label_lower,page="add"):
                    self.assertEqual(self.client.get(reverse(prefix+"_add")).status_code,200)
        model_admin=admin.site._registry[AuditLog]
        request=type("Request",(),{"user":self.editor})()
        self.assertFalse(model_admin.has_add_permission(request))
        self.assertFalse(model_admin.has_change_permission(request,log))
        self.assertFalse(model_admin.has_delete_permission(request,log))
        self.assertEqual(self.client.post(reverse("admin:events_auditlog_change",args=[log.pk]),{"action":"delete"}).status_code,403)

    def test_order_inline_capacity_failure_rolls_back_parent_and_audit(self):
        self.admin_login()
        before = AuditLog.objects.count()
        payload={"buyer":self.user.pk,"status":"new","expires_at_0":"","expires_at_1":"","total_amount":"1.00","items-TOTAL_FORMS":2,"items-INITIAL_FORMS":0,"items-0-ticket":self.ticket.pk,"items-0-status":"issued","items-1-ticket":self.ticket.pk,"items-1-status":"issued","_save":"Сохранить"}
        response=self.client.post(reverse("admin:events_order_add"),payload)
        self.assertEqual(response.status_code,200)
        self.assertContains(response,"сейчас не продаётся")
        self.assertEqual(Order.objects.count(),1)
        self.assertEqual(OrderItem.objects.count(),0)
        self.assertEqual(AuditLog.objects.count(),before)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status,Ticket.Status.ON_SALE)

    def test_order_inline_issue_and_snapshot_post_cannot_be_forged(self):
        self.admin_login()
        payload={"buyer":self.user.pk,"status":"confirmed","expires_at_0":"","expires_at_1":"","total_amount":"1.00","items-TOTAL_FORMS":1,"items-INITIAL_FORMS":0,"items-0-ticket":self.ticket.pk,"items-0-status":"issued","items-0-price":"0.01","items-0-created_by":self.user.pk,"_save":"Сохранить"}
        response=self.client.post(reverse("admin:events_order_add"),payload)
        self.assertEqual(response.status_code,302)
        item=OrderItem.objects.get()
        self.assertEqual(item.price,Decimal("1200.00"))
        self.assertEqual(item.order.total_amount,Decimal("1200.00"))
        self.assertEqual(item.created_by,self.editor)
        self.assertTrue(AuditLog.objects.filter(object_type="events.orderitem",object_id=str(item.pk),actor=self.editor).exists())
        response=self.client.post(reverse("admin:events_orderitem_change",args=[item.pk]),{"status":"used","price":"0.01","order":99999,"ticket":99999,"created_by":self.user.pk,"_save":"Сохранить"})
        self.assertEqual(response.status_code,302)
        item.refresh_from_db()
        self.assertEqual(item.status,"used")
        self.assertEqual(item.price,Decimal("1200.00"))
        self.assertEqual(item.created_by,self.editor)

    def test_invalid_admin_standalone_item_returns_form_error(self):
        self.admin_login()
        self.event.status=Event.Status.DRAFT
        self.event.save()
        response=self.client.post(reverse("admin:events_orderitem_add"),{"order":self.order.pk,"ticket":self.ticket.pk,"status":"issued","_save":"Сохранить"})
        self.assertContains(response,"только для опубликованного мероприятия")
        self.assertFalse(OrderItem.objects.exists())


@skipUnless(connection.vendor == "postgresql", "Проверка конкурентной выдачи требует PostgreSQL")
class ConcurrentSalesTests(TransactionTestCase):
    def test_two_connections_cannot_issue_last_ticket_twice(self):
        user=get_user_model().objects.create_user(username="concurrent")
        category=EventCategory.objects.create(name="Концерты")
        event=Event.objects.create(title="Концерт",slug="concurrent",description="Учебное событие",organizer=user,category=category,status="published")
        venue=Venue.objects.create(name="Сцена",address="Учебная улица",hall_name="Зал")
        session=EventSession.objects.create(event=event,venue=venue,starts_at=timezone.now()+timedelta(days=1),ends_at=timezone.now()+timedelta(days=1,hours=1))
        ticket=Ticket.objects.create(session=session,name="Последний билет",price="700.00",limit_count=1)
        orders=[Order.objects.create(buyer=user) for _ in range(2)]
        barrier=Barrier(2)

        def issue(order_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                OrderItem.objects.create(order_id=order_id,ticket_id=ticket.pk)
                return True
            except ValidationError:
                return False
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(issue,[order.pk for order in orders]))
        self.assertEqual(sorted(results),[False,True])
        ticket.refresh_from_db()
        self.assertEqual(ticket.sold_count,1)
        self.assertEqual(ticket.status,Ticket.Status.SOLD_OUT)
        self.assertEqual(OrderItem.objects.count(),1)
        self.assertEqual(sum(Order.objects.values_list("total_amount",flat=True)),Decimal("700.00"))
        # Проигравшая транзакция не должна оставлять лишнюю версию тарифа.
        self.assertEqual(
            list(ticket.history.order_by("history_id").values_list("history_type", "status")),
            [("+", Ticket.Status.ON_SALE), ("~", Ticket.Status.SOLD_OUT)],
        )
