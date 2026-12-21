from datetime import timedelta
from io import StringIO

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from .analytics import demand_report
from .models import Event, EventCategory, EventSession, Order, OrderItem, Ticket, Venue


class AnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now()
        cls.user = User.objects.create_user(username="organizer")
        category = EventCategory.objects.create(name="Кино")
        cls.event = Event.objects.create(title="Фильм", slug="movie", description="Описание", category=category,
            organizer=cls.user, status=Event.Status.PUBLISHED, publish=cls.now - timedelta(days=1))
        cls.place = Venue.objects.create(name="Кинотеатр", address="Москва", hall_name="Первый зал")
        cls.order = Order.objects.create(buyer=cls.user)

    def show(self, days):
        start = self.now + timedelta(days=days)
        return EventSession.objects.create(event=self.event, venue=self.place, starts_at=start,
                                           ends_at=start + timedelta(hours=2))

    def test_grouping_is_not_multiplied_by_join_and_returns_are_excluded(self):
        show = self.show(1)
        self.show(2)
        for name in ("Обычный", "Льготный"):
            t = Ticket.objects.create(session=show, name=name, price=300, limit_count=20)
            for status in ("issued","used","returned","cancelled"):
                item = OrderItem.objects.create(order=self.order,ticket=t)
                item.status = status
                item.save()
        data = demand_report()
        self.assertEqual(data["total"], {"events":1, "sessions":2, "issued":4})
        self.assertEqual(data["groups"][0]["share"], 100)
        self.assertEqual(data["chart"]["issued"], [4])
        self.assertEqual(data["top"][0].issued,4)

    def test_period_boundaries_and_empty_sales(self):
        for day in (-2, 0, 7, 8, 30, 31):
            self.show(day)
        for key, count in (("7",1),("30",3),("all",4),("bad",4)):
            data = demand_report(key, now=self.now)
            self.assertEqual(data["total"]["sessions"], count)
            self.assertEqual(data["groups"][0]["share"], 0)
            self.assertFalse(data["top"].exists())

    def test_unpublished_events_excluded(self):
        self.show(1)
        Event.objects.update(publish=self.now+timedelta(days=1))
        self.assertFalse(demand_report()["groups"])
        Event.objects.update(status="draft", publish=self.now)
        self.assertContains(self.client.get("/events/stats/"), "За этот период сеансов нет")

    def test_json_is_escaped_and_numbers_also_rendered_as_html(self):
        self.show(1)
        EventCategory.objects.update(name="Кино</script><script>1</script>")
        resp = self.client.get("/events/stats/")
        self.assertContains(resp, 'id="graph-data"')
        self.assertNotContains(resp, "Кино</script>")
        self.assertContains(resp, "Кино&lt;/script&gt;")
        self.assertContains(resp, 'data-metric="sessions">1<')
        self.assertContains(resp, "<tfoot>")


@override_settings(DEBUG=True)
class FakerTests(TestCase):
    def run_command(self, count):
        call_command("populate_db", count=count, stdout=StringIO())

    def test_fresh_load_repeat_and_grow(self):
        self.run_command(3)
        events = Event.objects.filter(slug__startswith="lab9-program-")
        self.assertEqual(events.count(), 3)
        self.assertEqual(EventSession.objects.filter(event__in=events).count(),4)
        counts = [model.objects.count() for model in (User, Event, EventSession, Ticket, Order, OrderItem)]
        self.run_command(3)
        self.assertEqual(counts,[model.objects.count() for model in (User, Event, EventSession, Ticket, Order, OrderItem)])
        self.run_command(4)
        self.assertEqual(events.count(),4)
        self.assertEqual(User.objects.filter(username__startswith="lab9_",is_active=False).count(),12)

    def test_refuses_unrelated_or_invalid_database(self):
        User.objects.create_user(username="other")
        for size in (0,1,19):
            with self.assertRaises(CommandError):
                self.run_command(size)
        self.assertEqual(User.objects.count(),1)
        self.assertFalse(Event.objects.exists())

    @override_settings(DEBUG=False)
    def test_no_production_population(self):
        with self.assertRaises(CommandError):
            self.run_command(1)
        self.assertFalse(User.objects.exists())
