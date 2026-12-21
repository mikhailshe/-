import re
import uuid
from decimal import Decimal
from pathlib import PurePosixPath
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.utils import timezone
from simple_history.models import HistoricalRecords
from accounts.models import AuditFields
from .uploads import event_image_path, validate_event_image


def validate_image_key(value):
    path = PurePosixPath(value)
    if not value or not re.fullmatch(r"[A-Za-z0-9_./-]+", value) or path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".avif"}:
        raise ValidationError("Укажите безопасный относительный путь изображения JPG, PNG, WEBP или AVIF.")


class ValidatedModel(AuditFields):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class PublishedManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(status=Event.Status.PUBLISHED)


class EventCategory(ValidatedModel):
    id = models.BigAutoField("Код категории", primary_key=True, db_column="category_id")
    name = models.CharField("Название", max_length=100, unique=True)

    class Meta:
        db_table = "event_categories"
        verbose_name = "категория мероприятий"
        verbose_name_plural = "категории мероприятий"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Venue(ValidatedModel):
    id = models.BigAutoField("Код площадки", primary_key=True, db_column="venue_id")
    name = models.CharField("Название", max_length=200)
    address = models.CharField("Адрес", max_length=300)
    hall_name = models.CharField("Зал", max_length=150)

    class Meta:
        db_table = "venues"
        verbose_name = "площадка"
        verbose_name_plural = "площадки"
        ordering = ["name", "hall_name"]

    def __str__(self):
        return f"{self.name}, {self.hall_name}"


class Event(ValidatedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        READY_FOR_REVIEW = "ready_for_review", "Готово к проверке"
        PUBLISHED = "published", "Опубликовано"
        SALES_STOPPED = "sales_stopped", "Продажи остановлены"
        CANCELLED = "cancelled", "Отменено"
        COMPLETED = "completed", "Завершено"

    id = models.BigAutoField("Код мероприятия", primary_key=True, db_column="event_id")
    title = models.CharField("Название", max_length=250)
    slug = models.SlugField("Короткое имя", max_length=250, unique=True, allow_unicode=True)
    description = models.TextField("Описание")
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Организатор", on_delete=models.PROTECT, related_name="events", db_column="organizer_id")
    category = models.ForeignKey(EventCategory, verbose_name="Категория", on_delete=models.PROTECT, related_name="events", db_column="category_id")
    age_rating = models.PositiveSmallIntegerField("Возрастное ограничение", choices=[(v, f"{v}+") for v in (0, 6, 12, 16, 18)], default=0)
    publish = models.DateTimeField("Дата публикации", default=timezone.now)
    status = models.CharField("Статус", max_length=20, choices=Status, default=Status.DRAFT)
    objects = models.Manager()
    published = PublishedManager()
    history = HistoricalRecords()

    class Meta:
        db_table = "events"
        ordering = ["-publish", "-pk"]
        indexes = [models.Index(fields=["-publish"], name="events_publish_desc_idx")]
        verbose_name = "мероприятие"
        verbose_name_plural = "мероприятия"

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("events:event_detail", args=[self.pk])

    @property
    def cover_image(self):
        images = [image for image in self.images.all() if image.url]
        return next((image for image in images if image.is_cover), images[0] if images else None)

    @property
    def next_session(self):
        return next((session for session in self.sessions.all() if session.starts_at > timezone.now()), None)

    @property
    def price_from(self):
        now = timezone.now()
        prices = []
        for session in self.sessions.all():
            if session.starts_at <= now:
                continue
            if hasattr(session, "best_price"):
                if session.best_price is not None:
                    prices.append(session.best_price)
            else:
                prices.extend(t.price for t in session.tickets.all()
                              if t.status == Ticket.Status.ON_SALE and t.remaining_count > 0)
        return min(prices, default=None)

    def save(self, *args, **kwargs):
        from django.db import transaction
        with transaction.atomic():
            if self.pk:
                type(self).objects.select_for_update().filter(pk=self.pk).first()
            return super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class EventImage(ValidatedModel):
    id = models.BigAutoField("Код изображения", primary_key=True, db_column="image_id")
    event = models.ForeignKey(Event, verbose_name="Мероприятие", on_delete=models.CASCADE, related_name="images", db_column="event_id")
    image = models.ImageField("Файл изображения", upload_to=event_image_path, blank=True, validators=[validate_event_image], help_text="JPG, PNG или WEBP до 5 МБ и 20 млн пикселей.")
    storage_key = models.CharField("Изображение из шаблона", max_length=300, blank=True, default="", validators=[validate_image_key], help_text="Для старых изображений. При загрузке файла оставьте это поле пустым.")
    alt_text = models.CharField("Описание изображения", max_length=250)
    is_cover = models.BooleanField("Обложка", default=False)
    sort_order = models.PositiveIntegerField("Порядок", default=0)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Загрузил", null=True, blank=True, on_delete=models.SET_NULL, related_name="uploaded_event_images", db_column="uploaded_by_user_id")

    class Meta:
        db_table = "event_images"
        verbose_name = "изображение мероприятия"
        verbose_name_plural = "изображения мероприятий"
        ordering = ["sort_order", "pk"]
        constraints = [models.UniqueConstraint(fields=["event"], condition=models.Q(is_cover=True), name="event_single_cover"), models.CheckConstraint(condition=models.Q(sort_order__gte=0), name="image_nonnegative_sort")]

    @property
    def url(self):
        if self.image and self.image.storage.exists(self.image.name):
            return self.image.url
        try:
            validate_image_key(self.storage_key)
        except ValidationError:
            return ""
        return static(self.storage_key)

    def clean(self):
        if not self.image and not self.storage_key:
            raise ValidationError("Загрузите файл изображения или укажите изображение из шаблона.")

    def __str__(self):
        return f"{self.event}: {self.alt_text}"


class EventSession(ValidatedModel):
    id = models.BigAutoField("Код сеанса", primary_key=True, db_column="session_id")
    event = models.ForeignKey(Event, verbose_name="Мероприятие", on_delete=models.PROTECT, related_name="sessions", db_column="event_id")
    venue = models.ForeignKey(Venue, verbose_name="Площадка", on_delete=models.PROTECT, related_name="sessions", db_column="venue_id")
    starts_at = models.DateTimeField("Начало")
    ends_at = models.DateTimeField("Окончание")
    history = HistoricalRecords()

    class Meta:
        db_table = "event_sessions"
        verbose_name = "сеанс"
        verbose_name_plural = "сеансы"
        ordering = ["starts_at", "pk"]
        constraints = [models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="session_end_after_start")]

    def clean(self):
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "Окончание должно быть позже начала."})
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(event_id=self.event_id).exists() and OrderItem.objects.filter(ticket__session_id=self.pk).exists():
            raise ValidationError({"event": "Нельзя переносить сеанс с выданными билетами в другое мероприятие."})

    def save(self, *args, **kwargs):
        from django.db import transaction
        with transaction.atomic():
            event_ids = {self.event_id}
            if self.pk:
                event_ids.update(type(self).objects.filter(pk=self.pk).values_list("event_id", flat=True))
            list(Event.objects.select_for_update().filter(pk__in=event_ids).order_by("pk"))
            return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.event} — {timezone.localtime(self.starts_at):%d.%m.%Y %H:%M}"


class Ticket(ValidatedModel):
    class Status(models.TextChoices):
        ON_SALE = "on_sale", "В продаже"
        SALES_STOPPED = "sales_stopped", "Продажи остановлены"
        SOLD_OUT = "sold_out", "Распродано"

    id = models.BigAutoField("Код типа билета", primary_key=True, db_column="ticket_id")
    session = models.ForeignKey(EventSession, verbose_name="Сеанс", on_delete=models.PROTECT, related_name="tickets", db_column="session_id")
    name = models.CharField("Название", max_length=150)
    price = models.DecimalField("Цена, ₽", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"), "Цена не может быть отрицательной.")])
    limit_count = models.PositiveIntegerField("Лимит билетов", default=0)
    status = models.CharField("Статус", max_length=20, choices=Status, default=Status.ON_SALE)
    history = HistoricalRecords()

    class Meta:
        db_table = "tickets"
        verbose_name = "тип билета"
        verbose_name_plural = "типы билетов"
        ordering = ["session__starts_at", "name"]
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=0), name="ticket_nonnegative_price"), models.CheckConstraint(condition=models.Q(limit_count__gte=0), name="ticket_nonnegative_limit")]

    @property
    def sold_count(self):
        return self.items.filter(status__in=OrderItem.ACTIVE_STATUSES).count() if self.pk else 0

    @property
    def remaining_count(self):
        taken = self.taken if hasattr(self, "taken") else self.sold_count
        return max(0, self.limit_count - taken)

    def clean(self):
        if self.pk and self.limit_count is not None and self.limit_count < self.sold_count:
            raise ValidationError({"limit_count": "Лимит не может быть меньше числа выданных и использованных билетов."})
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(session_id=self.session_id).exists() and self.items.exists():
            raise ValidationError({"session": "Нельзя менять сеанс типа билета с выданными позициями."})

    def save(self, *args, **kwargs):
        from .services import save_ticket
        return save_ticket(self, *args, **kwargs)

    def __str__(self):
        return f"{self.name} — {self.session}"


class Order(ValidatedModel):
    class Status(models.TextChoices):
        NEW = "new", "Создан"
        CONFIRMED = "confirmed", "Подтверждён"
        CANCELLED = "cancelled", "Отменён"
        EXPIRED = "expired", "Истёк"

    id = models.BigAutoField("Код заказа", primary_key=True, db_column="order_id")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Покупатель", on_delete=models.PROTECT, related_name="orders", db_column="buyer_id")
    total_amount = models.DecimalField("Стоимость состава, ₽", max_digits=10, decimal_places=2, default=Decimal("0.00"), editable=False)
    status = models.CharField("Статус", max_length=20, choices=Status, default=Status.NEW)
    expires_at = models.DateTimeField("Срок действия", null=True, blank=True)
    tickets = models.ManyToManyField(Ticket, through="OrderItem", verbose_name="Билеты", related_name="orders")

    class Meta:
        db_table = "orders"
        verbose_name = "заказ"
        verbose_name_plural = "заказы"
        ordering = ["-created_at", "-pk"]
        constraints = [models.CheckConstraint(condition=models.Q(total_amount__gte=0), name="order_nonnegative_total")]

    def save(self, *args, **kwargs):
        from .services import save_order
        return save_order(self, *args, **kwargs)

    def __str__(self):
        return f"Заказ №{self.pk or 'новый'}"


class OrderItem(ValidatedModel):
    class Status(models.TextChoices):
        ISSUED = "issued", "Выдан"
        USED = "used", "Использован"
        RETURNED = "returned", "Возвращён"
        CANCELLED = "cancelled", "Аннулирован"

    ACTIVE_STATUSES = (Status.ISSUED, Status.USED)
    id = models.BigAutoField("Код позиции", primary_key=True, db_column="item_id")
    order = models.ForeignKey(Order, verbose_name="Заказ", on_delete=models.PROTECT, related_name="items", db_column="order_id")
    ticket = models.ForeignKey(Ticket, verbose_name="Тип билета", on_delete=models.PROTECT, related_name="items", db_column="ticket_id")
    ticket_code = models.UUIDField("Код электронного билета", default=uuid.uuid4, unique=True, editable=False)
    price = models.DecimalField("Цена при выдаче, ₽", max_digits=10, decimal_places=2, default=Decimal("0.00"), editable=False)
    status = models.CharField("Статус", max_length=20, choices=Status, default=Status.ISSUED)
    issued_at = models.DateTimeField("Выдано", default=timezone.now, editable=False)

    class Meta:
        db_table = "order_items"
        verbose_name = "позиция заказа"
        verbose_name_plural = "позиции заказов"
        ordering = ["-issued_at", "-pk"]
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=0), name="item_nonnegative_price")]

    def clean(self):
        from .services import validate_item
        validate_item(self)

    def save(self, *args, **kwargs):
        from .services import save_item
        return save_item(self, *args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Выданные позиции нельзя удалять. Измените статус на «Возвращён» или «Аннулирован».")

    def __str__(self):
        return str(self.ticket_code)


class AuditLog(AuditFields):
    class Action(models.TextChoices):
        CREATE = "create", "Создание"
        UPDATE = "update", "Изменение"
        DELETE = "delete", "Удаление"
        PUBLISH = "publish", "Публикация"
        SALES_STOP = "sales_stop", "Остановка продаж"
        CANCEL = "cancel", "Отмена"

    id = models.BigAutoField("Код записи", primary_key=True, db_column="audit_id")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Пользователь", null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_entries", db_column="actor_user_id")
    object_type = models.CharField("Тип объекта", max_length=100)
    object_id = models.CharField("Код объекта", max_length=100)
    action = models.CharField("Действие", max_length=20, choices=Action)

    class Meta:
        db_table = "audit_log"
        verbose_name = "запись журнала"
        verbose_name_plural = "журнал действий"
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.get_action_display()}: {self.object_type} №{self.object_id}"
