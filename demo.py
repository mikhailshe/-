"""Локальная демонстрация. Не обращается к основной базе PostgreSQL."""
import os

import django
from django.core.management import call_command
from django.db import transaction


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "ticket_service.settings_demo"
    django.setup()
    from accounts.models import User
    from events.models import Event, Venue, EventCategory

    call_command("migrate", interactive=False, verbosity=0)
    with transaction.atomic():
        # Не загружаем фикстуру повторно поверх изменений пользователя.
        if not any(model.objects.exists() for model in (User, Event, Venue, EventCategory)):
            call_command("loaddata", "demo")
            call_command("setup_demo_accounts")
            # loaddata сохраняет с raw=True, поэтому начальные версии создаём отдельно.
            call_command("populate_history", auto=True, verbosity=0)
    print("Афиша     http://127.0.0.1:8000/events/")
    print("Админка   http://127.0.0.1:8000/admin/   (данные для входа в README.md)")
    call_command("runserver", "127.0.0.1:8000", use_reloader=False)


if __name__ == "__main__":
    main()
