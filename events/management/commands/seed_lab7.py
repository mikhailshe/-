"""Данные учебной афиши. Существующие сеансы, заказы и фотографии сохраняются."""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone

from accounts.models import Role, User
from events.models import (
    AuditLog, Event, EventCategory, EventImage, EventSession, Order, OrderItem, Ticket, Venue,
)


# Короткое имя, название, категория, обложка, альтернативный текст, описание, возраст.
EVENTS = [
    ("short-films", "Короткий метр", "Кино", "cinema", "Красные кресла кинозала",
     "Пять короткометражных фильмов о соседях в большом городе. После показа режиссёры расскажут, как снять историю за один день.", 16),
    ("four-seasons", "Времена года", "Классика", "strings", "Скрипачи камерного оркестра",
     "Камерный оркестр сопоставит два взгляда на смену сезонов. В первой части прозвучит музыка Вивальди, во второй — танго Пьяццоллы.", 6),
    ("motion", "В ритме улиц", "Танец", "dance", "Танцор в красном свете прожектора",
     "Три танцевальные команды переводят шум города на язык движения. В финале зрители выбирают музыку для импровизации.", 12),
    ("mountains", "Выше облаков", "Фестивали", "lake", "Горное озеро и домик на берегу",
     "Фестиваль горного кино. Два документальных фильма о походах, встреча с операторами и рассказ о съёмках на высоте.", 12),
    ("stars", "Как рождаются звёзды", "Лекции", "space", "Газовое облако в космосе",
     "На снимках туманностей проследим путь от облака газа до молодой звезды. После лекции можно задать вопросы астроному.", 6),
    ("city-walk", "Город в деталях", "Экскурсии", "architecture", "Геометрия светлого фасада",
     "На прогулке по набережной сравним фасады трёх эпох. Гид покажет, где искать старые вывески и как читать архитектурные чертежи.", 6),
    ("records", "Слушаем винил", "Джаз", "vinyl", "Дорожки виниловой пластинки",
     "Сравним несколько записей одной композиции и разберём, как звучат разные составы джазового трио. Ведущий принесёт оригинальные пластинки.", 12),
    ("film-camera", "Свет на плёнке", "Фотография", "camera", "Плёночный фотоаппарат и снимки",
     "Выставка уличной фотографии и рассказ о работе с плёнкой. Фотограф покажет, как выбрать кадр на контактном листе.", 0),
    ("clay", "Мастерская керамики", "Мастер-классы", "ceramics", "Светлые керамические вазы",
     "Слепим небольшую вазу и подберём глазурь. Глина и инструменты входят в стоимость, готовую работу можно забрать после обжига.", 12),
    ("nocturnes", "Ноктюрны Шопена", "Классика", "piano", "Клавиши фортепиано",
     "Сольная программа из ноктюрнов и прелюдий. Пианист расскажет, как меняется мелодия от первого эскиза до концертного исполнения.", 6),
]

# Для первых четырёх событий сохранены площадки предыдущей лабораторной.
PLACES = [
    ("Кинотеатр «Луч»", "улица Кино, 8", "Красный зал"),
    ("Дом музыки «Лира»", "Садовый проезд, 14", "Органный зал"),
    ("Центр танца «Импульс»", "улица Мастеров, 9", "Малая сцена"),
    ("Киноцентр «Высота»", "Болотный проезд, 11", "Зал 2"),
    ("Лекторий «Орбита»", "Звёздный переулок, 2", "Купол"),
    ("Бюро «Контур»", "Заречная набережная, 5", "Встреча у входа"),
    ("Клуб «Сторона Б»", "Малая улица, 4", "Гостиная"),
    ("Фотоцентр «Зерно»", "Полевой переулок, 10", "Белый зал"),
    ("Студия «Точка»", "Мастеровой проезд, 12", "Мастерская"),
]

# Событие, площадка, день от запуска, час, цена, выдано билетов.
PROGRAM = [
    ("city-music", "Сцена «Горизонт»", 1, 19, 1600, 2),
    ("art-exhibition", "Галерея «Форма»", 2, 12, 900, 1),
    ("jazz-evening", "Джаз-клуб «Такт»", 3, 20, 2400, 3),
    ("short-films", "Кинотеатр «Луч»", 4, 18, 650, 1),
    ("four-seasons", "Дом музыки «Лира»", 5, 19, 2200, 12),
    ("motion", "Центр танца «Импульс»", 6, 18, 1400, 9),
    ("theatre-evening", "Театр «Диалог»", 7, 19, 2800, 7),
    ("mountains", "Киноцентр «Высота»", 8, 17, 1350, 5),
    ("stars", "Лекторий «Орбита»", 9, 15, 0, 1),
    ("city-walk", "Бюро «Контур»", 10, 11, 350, 2),
    ("records", "Клуб «Сторона Б»", 11, 19, 500, 3),
    ("film-camera", "Фотоцентр «Зерно»", 12, 13, 550, 2),
    ("clay", "Студия «Точка»", 13, 12, 1100, 1),
    ("nocturnes", "Дом музыки «Лира»", 14, 18, 1900, 3),
    ("jazz-evening", "Джаз-клуб «Такт»", 18, 19, 2100, 1),
]


def add_program():
    organizer = User.objects.get(username="demo_organizer")
    buyer_role = Role.objects.get(name=Role.Name.BUYER)
    for name in Role.Name:
        Role.objects.get_or_create(name=name)
    buyers = []
    for i in range(1, 11):
        # У учебных зрителей нет прав и нет пароля для входа.
        buyer = User.objects.create_user(username=f"lab7_viewer_{i}", role=buyer_role,
                                         full_name=f"Зритель {i}", is_active=False)
        buyers.append(buyer)
    for name, address, hall in PLACES:
        Venue.objects.get_or_create(name=name, hall_name=hall, defaults={"address": "Москва, " + address})
    for slug, title, kind, cover, alt, description, age in EVENTS:
        category, _ = EventCategory.objects.get_or_create(name=kind)
        event = Event.objects.create(
            slug=slug, title=title, description=description, category=category, age_rating=age,
            organizer=organizer, status=Event.Status.PUBLISHED, created_by=organizer,
        )
        EventImage.objects.create(event=event, is_cover=True, alt_text=alt, uploaded_by=organizer,
                                  storage_key=f"events/img/{cover}.webp")
        AuditLog.objects.create(actor=organizer, object_type="events.event", object_id=str(event.pk),
                                action=AuditLog.Action.CREATE)
    add_sessions(buyers)


def add_sessions(buyers):
    today = timezone.localdate()
    for i, (slug, place, day, hour, price, count) in enumerate(PROGRAM):
        event = Event.objects.get(slug=slug)
        venue = Venue.objects.get(name=place)
        start = timezone.make_aware(datetime.combine(today + timedelta(days=day), time(hour)))
        session = EventSession.objects.create(event=event, venue=venue, starts_at=start,
                                               ends_at=start + timedelta(minutes=90))
        ticket = Ticket.objects.create(session=session, name="Входной билет", price=price, limit_count=60)
        if slug == "city-music":
            Ticket.objects.create(session=session, name="Ранний вход", price=450, limit_count=20,
                                  status=Ticket.Status.SALES_STOPPED)
        order = Order.objects.create(buyer=buyers[i % len(buyers)], status=Order.Status.CONFIRMED)
        for _ in range(count):
            OrderItem.objects.create(order=order, ticket=ticket)
        if slug == "four-seasons":
            returned = OrderItem.objects.create(order=order, ticket=ticket)
            returned.status = OrderItem.Status.RETURNED
            returned.save()


class Command(BaseCommand):
    help = "Заполнение локальной учебной базы «Афиши» для лабораторной работы № 7."

    def add_arguments(self, parser):
        parser.add_argument("--renew", action="store_true", help="Добавить показы, когда все учебные сеансы прошли.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Используйте только локальную учебную базу с DEBUG=True.")
        if not any(model.objects.exists() for model in (User, Event, Venue, EventCategory)):
            call_command("loaddata", "demo", verbosity=0)
            call_command("setup_demo_accounts", verbosity=0)
            call_command("populate_history", auto=True, verbosity=0)
        if not User.objects.filter(username="demo_organizer").exists():
            self.stdout.write("Это не учебная база. Данные не изменены.")
            return
        if Event.objects.filter(slug="four-seasons").exists():
            if not options["renew"]:
                self.stdout.write("Учебная афиша уже загружена.")
                return
            if EventSession.objects.filter(starts_at__gt=timezone.now()).exists():
                self.stdout.write("В расписании ещё есть будущие сеансы.")
                return
            buyers = list(User.objects.filter(username__startswith="lab7_viewer_").order_by("pk"))
            if not buyers:
                raise CommandError("Не найдены учебные зрители.")
            add_sessions(buyers)
        else:
            original = {"city-music", "art-exhibition", "jazz-evening", "theatre-evening"}
            if Event.objects.filter(slug__in=original).count() != len(original):
                self.stdout.write("Нет исходных мероприятий. Учебная выборка не добавлена.")
                return
            add_program()
        self.stdout.write(self.style.SUCCESS("Учебная афиша загружена."))
