from datetime import timedelta

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from .models import AuditLog, Event, EventCategory, EventSession, Order, OrderItem, Ticket, Venue


class EditorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user(username="editor", is_staff=True, is_superuser=True)
        cls.viewer = User.objects.create_user(username="viewer")
        cls.category = EventCategory.objects.create(name="Лекции")
        cls.venue = Venue.objects.create(name="Клуб", hall_name="Зал 1", address="Москва")
        cls.original = Event.objects.create(title="Маяк", description="Показ", slug="first",
            organizer=cls.staff, category=cls.category, status=Event.Status.PUBLISHED)
        cls.create = reverse("events:event_create")
        cls.edit = reverse("events:event_edit", args=[cls.original.pk])
        cls.delete = reverse("events:event_delete", args=[cls.original.pk])

    def setUp(self):
        self.client.force_login(self.staff)
        tomorrow = timezone.localtime() + timedelta(days=1)
        self.data = dict(title="Джаз на крыше", description="Большая программа",
                         category=self.category.pk, age_rating=12)
        self.session = dict(starts_at=tomorrow.strftime("%Y-%m-%dT%H:%M"),
                            venue=self.venue.pk, price="0", limit_count=15)

    def test_create_edit_delete_round_trip_and_audit(self):
        response = self.client.post(self.create, {**self.data, **self.session}, follow=True)
        self.assertContains(response, "Бесплатно")
        self.assertContains(response, "Свободных мест — 15 из 15")
        obj = Event.objects.get(title=self.data["title"])
        self.assertEqual(obj.created_by_id, self.staff.pk)
        self.assertContains(response, obj.slug)
        self.assertContains(response, self.venue.hall_name)
        self.assertContains(self.client.get("/"), obj.title)
        self.assertContains(self.client.get("/events/"), obj.title)
        change = reverse("events:event_edit", args=[obj.pk])
        self.client.post(change, dict(self.data, title="Премьера", organizer=self.viewer.pk, status="draft"))
        obj.refresh_from_db()
        self.assertEqual((obj.title, obj.organizer, obj.status), ("Премьера", self.staff, Event.Status.PUBLISHED))
        self.assertContains(self.client.get(obj.get_absolute_url()), "Премьера")
        delete = reverse("events:event_delete", args=[obj.pk])
        self.assertContains(self.client.get(delete), "Да, удалить")
        self.assertContains(self.client.post(delete, {"confirm":obj.pk}, follow=True), "удалено")
        self.assertEqual(self.client.get(obj.get_absolute_url()).status_code, 404)
        self.assertEqual(list(Event.objects.all()), [self.original])
        self.assertEqual((EventSession.objects.count(), Ticket.objects.count(), Venue.objects.count()), (0,0,1))
        self.assertEqual(list(AuditLog.objects.filter(object_type="events.event", object_id=str(obj.pk))
                             .order_by("pk").values_list("action",flat=True)), ["create","update","delete"])
        self.assertEqual(Event.history.filter(id=obj.pk).count(), 3)

    def test_untimed_event_and_duplicate_name(self):
        for _ in range(2):
            self.assertContains(self.client.post(self.create, self.data, follow=True), "Новые даты ещё не объявлены")
        self.assertEqual(Event.objects.filter(title=self.data["title"]).values("slug").distinct().count(),2)

    def test_invalid_input_no_partial_save(self):
        for data in ({}, dict(self.data, title="  "), dict(self.data, venue=self.venue.pk),
                     {**self.data, **self.session, "price":-1},
                     {**self.data, **self.session, "starts_at":"2000-01-01T10:00"}):
            self.assertContains(self.client.post(self.create,data), 'role="alert"')
        self.assertEqual(Event.objects.count(),1)
        self.assertFalse(AuditLog.objects.exists())

    def test_delete_requires_confirmation_and_csrf(self):
        self.client.get(self.delete)
        self.client.post(self.delete, {"confirm":999})
        self.assertTrue(Event.objects.filter(pk=self.original.pk).exists())
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        self.assertEqual(client.post(self.delete, {"confirm":self.original.pk}).status_code,403)
        self.assertTrue(Event.objects.filter(pk=self.original.pk).exists())

    def test_orders_prevent_deletion_even_after_return(self):
        self.client.post(self.create, {**self.data, **self.session})
        ticket = Ticket.objects.get()
        obj = ticket.session.event
        item = OrderItem.objects.create(ticket=ticket, order=Order.objects.create(buyer=self.viewer))
        for status in ("issued", "returned"):
            item.status = status
            item.save()
            reply = self.client.post(reverse("events:event_delete", args=[obj.pk]), {"confirm":obj.pk})
            self.assertContains(reply, "Удаление заблокировано")
            self.assertTrue(Event.objects.filter(pk=obj.pk).exists())
            self.assertTrue(Ticket.objects.filter(pk=ticket.pk).exists())

    def test_entry_points_restrict_writes(self):
        self.client.logout()
        for url in (self.create, self.edit, self.delete):
            self.assertEqual(self.client.post(url,self.data).status_code,302)
        self.client.force_login(self.viewer)
        for url in (self.create, self.edit, self.delete):
            self.assertEqual(self.client.post(url,self.data).status_code,403)
        self.assertEqual(self.client.get("/events/99999999999999999999999/").status_code,404)
        self.assertEqual(self.client.put(self.original.get_absolute_url() + "edit/").status_code,403)
        self.assertEqual(Event.objects.count(),1)

    def test_hidden_events_stay_private(self):
        Event.objects.filter(pk=self.original.pk).update(status=Event.Status.DRAFT)
        for url in (self.original.get_absolute_url(), self.edit, self.delete):
            self.assertEqual(self.client.get(url).status_code,404)
