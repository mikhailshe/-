from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from accounts.models import Role, User


DEMO_PASSWORD = "123456"
DEMO_ACCOUNTS = (
    ("demo_admin", "Учебный администратор", "admin", True),
    ("demo_organizer", "Анна Демонстрационная", "organizer", False),
    ("demo_buyer", "Иван Учебный", "buyer", False),
)


def matches_demo(user, full_name, role, admin):
    return (
        user.full_name == full_name and user.role.name == role
        and user.email == "" and user.phone == "" and user.is_active
        and user.is_staff == admin and user.is_superuser == admin
        and not user.groups.exists() and not user.user_permissions.exists()
    )


class Command(BaseCommand):
    help = "Создать локальные учебные учётные записи, перечисленные в README."

    def add_arguments(self, parser):
        parser.add_argument("--reset-demo-passwords", action="store_true", help="Вернуть учебный пароль только точно распознанным демонстрационным учёткам.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Учебные учётки разрешены только при DEBUG=True для локального запуска.")
        try:
            with transaction.atomic():
                users = {user.username: user for user in User.objects.select_for_update(of=("self",)).select_related("role").filter(username__in=[row[0] for row in DEMO_ACCOUNTS])}
                for username, full_name, role, admin in DEMO_ACCOUNTS:
                    user = users.get(username)
                    if user and not matches_demo(user, full_name, role, admin):
                        raise CommandError(f"Имя {username} занято другой учётной записью. Ничего не изменено.")
                    if user and user.has_usable_password() and not check_password(DEMO_PASSWORD, user.password) and not options["reset_demo_passwords"]:
                        raise CommandError(f"У {username} изменён учебный пароль. Для его возврата используйте --reset-demo-passwords. Ничего не изменено.")
                for username, full_name, role, admin in DEMO_ACCOUNTS:
                    user = users.get(username)
                    if user is None:
                        User.objects.create_user(username=username, password=DEMO_PASSWORD, role=Role.objects.get(name=role), full_name=full_name, first_name="Администратор" if admin else "", email="", phone="", is_active=True, is_staff=admin, is_superuser=admin)
                    elif not check_password(DEMO_PASSWORD, user.password):
                        user.set_password(DEMO_PASSWORD)
                        user.save(update_fields=("password", "updated_at"))
        except IntegrityError:
            raise CommandError("Учётные записи изменились во время выполнения. Ничего не сохранено; повторите команду.") from None
        self.stdout.write(self.style.SUCCESS("Готовы demo_admin, demo_organizer и demo_buyer. Данные для входа указаны в README.md."))
