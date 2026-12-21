from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from .models import (
    AuditLog, Event, EventCategory, EventImage, EventSession, Order, OrderItem, Ticket, Venue,
)
from .queries import collections, public_events


class HomeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now()
        cls.user = User.objects.create_user(username="organizer")
        cls.category = EventCategory.objects.create(name="Концерты")
        cls.venue = Venue.objects.create(name="Клуб «Синий дом»", address="Москва", hall_name="Зал")
        cls.event = Event.objects.create(
            title="Вечер джаза", slug="evening", category=cls.category, organizer=cls.user,
            status=Event.Status.PUBLISHED, description="Фортепиано и контрабас",
            publish=cls.now - timedelta(days=1),
        )

    def add_show(self, day=1, price=800, capacity=10):
        start = self.now + timedelta(days=day)
        session = EventSession.objects.create(
            event=self.event, venue=self.venue, starts_at=start, ends_at=start + timedelta(hours=2),
        )
        return Ticket.objects.create(session=session, name="Вход", price=price, limit_count=capacity)

    def issue(self, ticket):
        order = Order.objects.create(buyer=self.user, status=Order.Status.CONFIRMED)
        return OrderItem.objects.create(order=order, ticket=ticket)

    def test_home_and_three_full_lists(self):
        for day in range(6, 0, -1):
            self.issue(self.add_show(day, 1000 - 20 * day))
        # Один запрос на каждый список и один на его картинки, независимо от количества сеансов.
        with self.assertNumQueries(6):
            response = self.client.get(reverse("home"))
        self.assertEqual(len(response.context["widgets"]), 3)
        for widget in response.context["widgets"]:
            url = reverse("events:" + widget["key"])
            self.assertContains(response, f'href="{url}"')
            self.assertEqual(len(widget["sessions"]), 4)
            self.assertEqual(len(self.client.get(url).context["sessions"]), 6)
        self.assertContains(response, f'href="{self.event.get_absolute_url()}#session-', count=12)
        self.assertEqual(collections()["schedule"][0].starts_at, self.now + timedelta(days=1))

    def test_draft_cancelled_and_scheduled_publication_are_hidden(self):
        self.add_show()
        for status in (Event.Status.DRAFT, Event.Status.CANCELLED, Event.Status.SALES_STOPPED):
            self.event.status = status
            self.event.save()
            self.assertNotContains(self.client.get("/"), self.event.title)
            self.assertNotContains(self.client.get("/events/", {"q": "джаз"}), self.event.title)
            self.assertEqual(self.client.get(self.event.get_absolute_url()).status_code, 404)
        self.event.status = Event.Status.PUBLISHED
        self.event.publish = self.now + timedelta(hours=1)
        self.event.save()
        self.assertFalse(collections()["schedule"].exists())
        self.assertEqual(self.client.get(self.event.get_absolute_url()).status_code, 404)

    def test_ignore_past_and_started_screenings(self):
        self.add_show(day=-1, price=30)
        self.add_show(day=0, price=40)
        ticket = self.add_show(price=1200)
        self.assertEqual(collections(self.now)["schedule"].get().pk, ticket.session_id)
        self.assertFalse(collections(self.now)["budget"].exists())
        self.assertEqual(public_events().get().price_from, 1200)

    def test_cheapest_available_ticket_same_session_only(self):
        ticket = self.add_show(price=1600)
        Ticket.objects.create(session=ticket.session, name="Ранний", price=450, limit_count=5,
                              status=Ticket.Status.SALES_STOPPED)
        self.add_show(day=2, price=0)
        self.add_show(day=3, price=1000)
        self.add_show(day=4, price="1000.01")
        rows = collections()
        self.assertEqual(rows["schedule"][0].best_price, 1600)
        self.assertEqual([s.best_price for s in rows["budget"]], [0, 1000])
        self.assertContains(self.client.get("/"), "Бесплатно")

    def test_exhausted_limit_and_stale_status(self):
        ticket = self.add_show(capacity=1)
        item = self.issue(ticket)
        self.assertFalse(collections()["schedule"].exists())
        Ticket.objects.filter(pk=ticket.pk).update(status=Ticket.Status.ON_SALE)
        self.assertFalse(collections()["schedule"].exists())
        item.status = OrderItem.Status.RETURNED
        item.save()
        self.assertEqual(collections()["schedule"].get().best_price, 800)
        self.assertFalse(collections()["popular"].exists())

    def test_popularity_counts_active_items_across_tariffs(self):
        first = self.add_show(day=1)
        second = self.add_show(day=2)
        self.issue(first)
        self.issue(second)
        other = Ticket.objects.create(session=second.session, name="Ложа", price=1500, limit_count=8)
        used = self.issue(other)
        used.status = OrderItem.Status.USED
        used.save()
        for status in (OrderItem.Status.RETURNED, OrderItem.Status.CANCELLED):
            item = self.issue(first)
            item.status = status
            item.save()
        self.assertEqual([(s.pk, s.issued) for s in collections()["popular"]],
                         [(second.session_id, 2), (first.session_id, 1)])

    def test_search_four_fields_cyrillic_distinct_and_filter(self):
        self.add_show()
        self.add_show(day=2)
        for query in ("  дЖаЗ  ", "фОРТеПиано", "КОНЦЕРТЫ", "Синий дом"):
            response = self.client.get("/events/", {"q": query, "category": self.category.pk})
            self.assertEqual(list(response.context["events"]), [self.event])
            self.assertContains(response, self.event.title, count=1)
        self.assertContains(self.client.get("/events/", {"q": "джаз", "category": 123}), "Ничего не найдено")

    def test_special_characters_and_empty_search(self):
        for query in (".*", "%", "_", "()", "[", "<script>"):
            result = self.client.get("/events/", {"q": query})
            self.assertContains(result, "Ничего не найдено")
            self.assertNotContains(result, "<script>")
        self.assertEqual(list(self.client.get("/events/", {"q": "   "}).context["events"]), [self.event])

    def test_empty_widgets_and_event_without_dates(self):
        response = self.client.get("/")
        self.assertContains(response, 'class="blank"', count=3)
        self.assertContains(self.client.get(self.event.get_absolute_url()), "Новые даты ещё не объявлены")


@override_settings(DEBUG=True)
class SeedTests(TestCase):
    def test_all_domain_tables_and_repeat_run(self):
        def seed(*args):
            call_command("seed_lab7", *args, stdout=StringIO())
        models = [Role, User, EventCategory, Event, Venue, EventSession, EventImage, Ticket,
                  Order, OrderItem, AuditLog, Event.history.model, Ticket.history.model,
                  EventSession.history.model]
        seed()
        counts = {model: model.objects.count() for model in models}
        for model, count in counts.items():
            self.assertGreaterEqual(count, 10, model._meta.db_table)
        self.assertEqual(collections()["popular"][0].issued, 12)
        seed()
        seed("--renew")
        self.assertEqual({model: model.objects.count() for model in models}, counts)
