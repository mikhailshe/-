"""ЛР 9. Дополнение учебной афиши. Существующие сведения и заказы не меняются."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone
from faker import Faker

from accounts.models import Role, User
from events.models import (
    AuditLog, Event, EventCategory, EventImage, EventSession, Order, OrderItem, Ticket, Venue,
)


# Тематика, площадка и обложка выбраны согласованно. Даты, цены, имена и спрос даёт Faker.
PROGRAM = [
    ("Джаз", "Синий час", "Джаз-клуб «Такт»", "jazz-evening",
     "Фортепиано и контрабас ведут диалог о ночном городе. Во второй части прозвучат импровизации по просьбам зала."),
    ("Кино", "Город в одном кадре", "Кинотеатр «Луч»", "cinema",
     "Покажем короткие фильмы, снятые без монтажных склеек. После показа разберём работу оператора."),
    ("Классика", "Музыка при свечах", "Дом музыки «Лира»", "strings",
     "Струнный квартет исполнит миниатюры Моцарта и Гайдна. Между пьесами музыканты расскажут о своих инструментах."),
    ("Лекции", "Путеводитель по небу", "Лекторий «Орбита»", "space",
     "Составим карту созвездий и научимся ориентироваться по звёздам. В конце встречи сверим карту с проекцией неба."),
    ("Театр", "Письма издалека", "Театр «Диалог»", "theatre-evening",
     "Два актёра читают письма из разных эпох. Звуки вокзала и голоса прохожих становятся частью спектакля."),
    ("Фотография", "После дождя", "Фотоцентр «Зерно»", "camera",
     "Посмотрим серию уличных снимков и разберём, как работать с отражениями в лужах и витринах."),
    ("Концерты", "Городские волны", "Сцена «Горизонт»", "hero-concert",
     "Молодые группы играют акустические версии своих песен. В финале музыканты соберутся на одной сцене."),
    ("Экскурсии", "За фасадами", "Бюро «Контур»", "architecture",
     "Пройдём по старым переулкам и увидим дворы, которые скрываются за парадными фасадами. Маршрут пешеходный."),
    ("Кино", "Субботняя синематека", "Киноцентр «Высота»", "cinema",
     "Две короткие комедии с живым музыкальным сопровождением. После показа пианист ответит на вопросы зрителей."),
    ("Мастер-классы", "Форма и глина", "Студия «Точка»", "ceramics",
     "Участники вылепят чашку из шамотной глины. Мастер покажет, как обработать край и закрепить ручку."),
    ("Выставки", "Линии и плоскости", "Галерея «Форма»", "art-exhibition",
     "Куратор проведёт по выставке абстрактной графики и покажет, как меняется композиция при смене масштаба."),
    ("Танец", "Ритм перехода", "Центр танца «Импульс»", "dance",
     "Пластический спектакль о встречах в метро. Танцоры используют записи поездов и шагов как музыкальную основу."),
    ("Джаз", "Ночь на виниле", "Клуб «Сторона Б»", "vinyl",
     "Слушаем редкие записи джазовых квартетов и сравниваем разные исполнения одной мелодии."),
    ("Классика", "Утро с Бахом", "Дом музыки «Лира»", "piano",
     "В программе клавирные прелюдии и фуги. Пианист покажет, как услышать отдельные голоса в полифонии."),
    ("Фестивали", "Ветер с озера", "Киноцентр «Высота»", "lake",
     "В программу вошли три фильма о путешествиях по воде. Авторы поделятся историями съёмок на природе."),
    ("Лекции", "Свет далёких галактик", "Лекторий «Орбита»", "space",
     "На примерах снимков галактик выясним, как астрономы определяют расстояние до источника света."),
    ("Концерты", "Звук набережной", "Сцена «Горизонт»", "hero-concert",
     "Живой концерт с полевыми записями Москвы. В перерыве зрители попробуют узнать районы по звукам улиц."),
    ("Театр", "Третий звонок", "Театр «Диалог»", "theatre-evening",
     "Комедия о том, как труппа готовится к премьере. Зрители увидят одну репетицию глазами трёх персонажей."),
]


class Command(BaseCommand):
    help = "Добавить учебные данные Faker в локальную демонстрацию CoreBiz."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=len(PROGRAM), help="Число сюжетов от 1 до 18")
        parser.add_argument("--seed", type=int, default=251672, help="Начальное значение генератора")

    @transaction.atomic
    def handle(self, *args, **options):
        count = options["count"]
        if not settings.DEBUG or not 1 <= count <= len(PROGRAM):
            raise CommandError("Нужны DEBUG=True и число сюжетов от 1 до 18.")
        if not User.objects.exists() and not Event.objects.exists():
            call_command("seed_lab7", verbosity=0)
        organizer = User.objects.filter(username="demo_organizer").first()
        if not organizer or not Event.objects.filter(slug="four-seasons").exists():
            raise CommandError("Не найдена учебная афиша № 7. Используйте отдельную демонстрационную базу.")
        fake = Faker("ru_RU")
        fake.seed_instance(options["seed"])
        role = Role.objects.get(name=Role.Name.BUYER)
        viewers = []
        for i in range(12):
            username = f"lab9_viewer_{i+1:02d}"
            full_name = fake.name()
            profile = User.objects.filter(username=username, is_active=False, role=role).first()
            if profile is None:
                if User.objects.filter(username=username).exists():
                    raise CommandError("Имя учебного зрителя занято другой учётной записью.")
                profile = User.objects.create_user(username=username, role=role, full_name=full_name, is_active=False)
            viewers.append(profile)

        today = timezone.localdate()
        new_events = shows = issued = 0
        for i, (kind, title, place, cover, description) in enumerate(PROGRAM[:count], 1):
            slug = f"lab9-program-{i:02d}"
            # Отдельная последовательность для каждого сюжета. --count можно увеличивать поэтапно.
            fake.seed_instance(options["seed"] + i)
            if Event.objects.filter(slug=slug).exists():
                continue
            category = EventCategory.objects.get(name=kind)
            venue = Venue.objects.get(name=place)
            event = Event.objects.create(title=title, description=description, slug=slug,
                category=category, organizer=organizer, created_by=organizer, status=Event.Status.PUBLISHED,
                age_rating=fake.random_element((0, 6, 12, 16)), publish=timezone.now() - timedelta(days=i+1))
            new_events += 1
            EventImage.objects.create(event=event, is_cover=True, storage_key=f"events/img/{cover}.webp",
                                      alt_text=f"Иллюстрация к событию «{title}»", uploaded_by=organizer)
            AuditLog.objects.create(actor=organizer, object_type="events.event", object_id=str(event.pk),
                                    action=AuditLog.Action.CREATE)
            for offset in ([0, 18] if i % 3 == 0 else [0]):
                day = today + timedelta(days=4 + i + offset)
                hour = fake.random_element((10, 14, 16, 20))
                start = timezone.make_aware(datetime.combine(day, time(hour, 30)))
                while EventSession.objects.filter(venue=venue, starts_at__lt=start+timedelta(minutes=90),
                                                   ends_at__gt=start).exists():
                    start += timedelta(days=1)
                session = EventSession.objects.create(event=event, venue=venue, starts_at=start,
                                                       ends_at=start+timedelta(minutes=90))
                shows += 1
                price = Decimal(fake.random_int(min=5, max=27) * 100)
                ticket = Ticket.objects.create(session=session, name="Входной билет", price=price,
                                               limit_count=fake.random_int(min=20, max=80))
                order = Order.objects.create(buyer=fake.random_element(viewers), status=Order.Status.CONFIRMED)
                for _ in range(fake.random_int(min=1, max=10)):
                    OrderItem.objects.create(ticket=ticket, order=order)
                    issued += 1
        self.stdout.write(self.style.SUCCESS(
            f"Faker · добавлено мероприятий: {new_events}, сеансов: {shows}, билетов: {issued}."))
