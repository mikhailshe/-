from io import StringIO
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from .models import Role, User


@override_settings(DEBUG=True)
class DemoAccountTests(TestCase):
    def setup_demo(self, *args):
        call_command("setup_demo_accounts", *args, stdout=StringIO())

    def test_fresh_accounts_and_idempotence(self):
        self.setup_demo()
        self.assertEqual(User.objects.count(), 3)
        before = list(User.objects.order_by("pk").values("pk", "password", "role_id", "is_staff", "updated_at"))
        self.setup_demo()
        self.assertEqual(before, list(User.objects.order_by("pk").values("pk", "password", "role_id", "is_staff", "updated_at")))
        for username in ("demo_admin", "demo_organizer", "demo_buyer"):
            user = User.objects.get(username=username)
            self.assertTrue(user.check_password("123456"))
            self.assertNotEqual(user.password, "123456")
            self.assertTrue(self.client.login(username=username, password="123456"))
            self.assertEqual(self.client.get("/admin/").status_code, 200 if username == "demo_admin" else 302)
            self.client.logout()
        with self.assertRaises(ValidationError):
            password_validation.validate_password("123456")

    def test_recognizes_old_fixture_and_preserves_unrelated_user(self):
        old = User.objects.create_user(username="demo_organizer", full_name="Анна Демонстрационная", role=Role.objects.get(name="organizer"))
        other = User.objects.create_superuser(username="my_admin", password="Other-Test-7182!")
        self.setup_demo()
        old.refresh_from_db()
        other.refresh_from_db()
        self.assertTrue(old.check_password("123456"))
        self.assertFalse(old.is_staff)
        self.assertTrue(other.check_password("Other-Test-7182!"))
        self.assertEqual(User.objects.get(username="demo_organizer").pk, old.pk)

    def test_collision_rolls_back_all_accounts_even_with_reset_flag(self):
        foreign = User.objects.create_user(username="demo_buyer", full_name="Другой человек", email="other@example.invalid", password="Other-Test-7182!")
        for args in ((), ("--reset-demo-passwords",)):
            with self.subTest(args=args), self.assertRaises(CommandError):
                self.setup_demo(*args)
            self.assertEqual(User.objects.count(), 1)
            foreign.refresh_from_db()
            self.assertTrue(foreign.check_password("Other-Test-7182!"))
            self.assertFalse(User.objects.filter(username="demo_admin").exists())

    def test_changed_demo_password_requires_explicit_reset(self):
        self.setup_demo()
        user = User.objects.get(username="demo_organizer")
        user.set_password("Chosen-Test-8419!")
        user.save()
        with self.assertRaises(CommandError):
            self.setup_demo()
        user.refresh_from_db()
        self.assertTrue(user.check_password("Chosen-Test-8419!"))
        self.setup_demo("--reset-demo-passwords")
        user.refresh_from_db()
        self.assertTrue(user.check_password("123456"))

    def test_fresh_fixture_has_three_demo_accounts_and_static_photos(self):
        call_command("loaddata", "demo", stdout=StringIO())
        self.setup_demo()
        from events.models import Event
        self.assertEqual(User.objects.count(), 3)
        self.assertTrue(all(user.check_password("123456") for user in User.objects.all()))
        self.assertTrue(all(event.cover_image.url.startswith("/static/") for event in Event.published.all()))

    @override_settings(DEBUG=False)
    def test_refuses_nonlocal_configuration(self):
        with self.assertRaises(CommandError):
            self.setup_demo()
        self.assertEqual(User.objects.count(), 0)
