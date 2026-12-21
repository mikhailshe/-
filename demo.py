"""Локальная демонстрация. Не обращается к основной базе PostgreSQL."""
import os
import sys

import django
from django.core.management import call_command


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "ticket_service.settings_demo"
    django.setup()
    call_command("migrate", interactive=False, verbosity=0)
    # Если все учебные даты прошли, при запуске добавится очередной цикл.
    call_command("seed_lab7", renew=True)
    from accounts.models import User
    from events.models import Event
    # Автозагрузка только при первом запуске. Удалённые через сайт записи не возвращаются.
    if User.objects.filter(username="demo_organizer").exists() and Event.objects.filter(
            slug="four-seasons").exists() and not User.objects.filter(username="lab9_viewer_01").exists():
        call_command("populate_db")
    if "--admin" in sys.argv[1:]:
        print("Создайте нового администратора локальной базы. Введите свободное имя, например editor.")
        call_command("createsuperuser")
    print("Статистика   http://127.0.0.1:8000/events/stats/")
    print("Главная   http://127.0.0.1:8000/")
    print("Каталог   http://127.0.0.1:8000/events/")
    print("Админка   http://127.0.0.1:8000/admin/   (инструкция в README.md)")
    call_command("runserver", "127.0.0.1:8000", use_reloader=False)


if __name__ == "__main__":
    main()
