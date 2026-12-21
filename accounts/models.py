from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower


class AuditFields(models.Model):
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Изменено", auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор создания", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_column="created_by_user_id")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор изменения", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", db_column="updated_by_user_id")

    class Meta:
        abstract = True


class Role(AuditFields):
    class Name(models.TextChoices):
        BUYER = "buyer", "Покупатель"
        ORGANIZER = "organizer", "Организатор"
        ADMIN = "admin", "Администратор"
        EDITOR = "editor", "Редактор афиши"
        CASHIER = "cashier", "Кассир"
        USHER = "usher", "Контролёр"
        CURATOR = "curator", "Куратор"
        SUPPORT = "support", "Специалист поддержки"
        ANALYST = "analyst", "Аналитик"
        MANAGER = "manager", "Менеджер площадки"

    id = models.BigAutoField("Код роли", primary_key=True, db_column="role_id")
    name = models.CharField("Роль", max_length=20, unique=True, choices=Name)

    class Meta:
        db_table = "roles"
        verbose_name = "роль"
        verbose_name_plural = "роли"
        ordering = ["name"]

    def __str__(self):
        return self.get_name_display()


class UserManager(DjangoUserManager):
    def _create_user(self, username, email, password, **extra_fields):
        if "role" not in extra_fields and "role_id" not in extra_fields:
            name = Role.Name.ADMIN if extra_fields.get("is_staff") or extra_fields.get("is_superuser") else Role.Name.BUYER
            extra_fields["role"] = Role.objects.db_manager(self._db).get_or_create(name=name)[0]
        return super()._create_user(username, email, password, **extra_fields)


class User(AbstractUser, AuditFields):
    id = models.BigAutoField("Код пользователя", primary_key=True, db_column="user_id")
    password = models.CharField("Пароль", max_length=128, db_column="password_hash")
    role = models.ForeignKey(Role, verbose_name="Роль", on_delete=models.PROTECT, related_name="users", db_column="role_id")
    full_name = models.CharField("Полное имя", max_length=250, blank=True)
    phone = models.CharField("Телефон", max_length=30, blank=True)
    email = models.EmailField("Электронная почта", blank=True)
    objects = UserManager()

    class Meta:
        db_table = "users"
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        constraints = [models.UniqueConstraint(Lower("email"), condition=~models.Q(email=""), name="user_nonempty_email_ci_unique")]

    def clean(self):
        super().clean()
        if self.email and type(self).objects.exclude(pk=self.pk).filter(email__iexact=self.email).exists():
            raise ValidationError({"email": "Пользователь с такой электронной почтой уже существует."})

    def save(self, *args, **kwargs):
        if not self.role_id:
            name = Role.Name.ADMIN if self.is_staff or self.is_superuser else Role.Name.BUYER
            self.role = Role.objects.db_manager(kwargs.get("using") or self._state.db).get_or_create(name=name)[0]
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.username


for name, label in {"username": "Имя пользователя", "first_name": "Имя", "last_name": "Фамилия", "is_staff": "Доступ к администрированию", "is_active": "Активен", "is_superuser": "Суперпользователь", "last_login": "Последний вход", "date_joined": "Дата регистрации", "groups": "Группы", "user_permissions": "Права пользователя"}.items():
    User._meta.get_field(name).verbose_name = label
