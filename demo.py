"""Локальная демонстрация. Не обращается к основной базе PostgreSQL."""
import os

import django
from django.core.management import call_command


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "ticket_service.settings_demo"
    django.setup()
    call_command("migrate", interactive=False, verbosity=0)
    # Если все учебные даты прошли, при запуске добавится очередной цикл.
    call_command("seed_lab7", renew=True)
    print("Главная   http://127.0.0.1:8000/")
    print("Каталог   http://127.0.0.1:8000/events/")
    print("Админка   http://127.0.0.1:8000/admin/   (данные для входа в README.md)")
    call_command("runserver", "127.0.0.1:8000", use_reloader=False)


if __name__ == "__main__":
    main()
