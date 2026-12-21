import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models.functions import Lower


def restore_profiles(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    Role = apps.get_model("accounts", "Role")
    Event = apps.get_model("events", "Event")
    alias = schema_editor.connection.alias
    duplicates = User.objects.using(alias).exclude(email="").annotate(email_key=Lower("email")).values("email_key").annotate(count=models.Count("pk")).filter(count__gt=1)
    if duplicates.exists():
        raise RuntimeError("Обнаружены повторяющиеся непустые адреса электронной почты. Устраните дубликаты перед обновлением; данные не изменены.")
    roles = {name: Role.objects.using(alias).create(name=name) for name in ("buyer", "organizer", "admin")}
    organizer_ids = set(Event.objects.using(alias).values_list("organizer_id", flat=True))
    for user in User.objects.using(alias).all().iterator():
        name = "admin" if user.is_staff or user.is_superuser else "organizer" if user.pk in organizer_ids else "buyer"
        User.objects.using(alias).filter(pk=user.pk).update(role_id=roles[name].pk, full_name=" ".join(part for part in (user.first_name, user.last_name) if part), created_at=user.date_joined, updated_at=user.date_joined)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_simplify_users")]
    operations = [
        migrations.CreateModel(
            name="Role",
            fields=[
                ("id", models.BigAutoField("Код роли", primary_key=True, serialize=False, db_column="role_id")),
                ("name", models.CharField("Роль", max_length=20, unique=True, choices=[("buyer", "Покупатель"), ("organizer", "Организатор"), ("admin", "Администратор")])),
                ("created_at", models.DateTimeField("Создано", auto_now_add=True)),
                ("updated_at", models.DateTimeField("Изменено", auto_now=True)),
                ("created_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор создания", null=True, blank=True, db_column="created_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
                ("updated_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор изменения", null=True, blank=True, db_column="updated_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
            ],
            options={"db_table": "roles", "verbose_name": "роль", "verbose_name_plural": "роли", "ordering": ["name"]},
        ),
        migrations.AddField("user", "role", models.ForeignKey("accounts.role", verbose_name="Роль", null=True, db_column="role_id", related_name="users", on_delete=django.db.models.deletion.PROTECT)),
        migrations.AddField("user", "full_name", models.CharField("Полное имя", max_length=250, blank=True)),
        migrations.AddField("user", "phone", models.CharField("Телефон", max_length=30, blank=True)),
        migrations.AddField("user", "created_at", models.DateTimeField("Создано", auto_now_add=True, null=True)),
        migrations.AddField("user", "updated_at", models.DateTimeField("Изменено", auto_now=True, null=True)),
        migrations.AddField("user", "created_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор создания", null=True, blank=True, db_column="created_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
        migrations.AddField("user", "updated_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор изменения", null=True, blank=True, db_column="updated_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
        migrations.RunPython(restore_profiles, migrations.RunPython.noop),
        migrations.AlterField("user", "role", models.ForeignKey("accounts.role", verbose_name="Роль", db_column="role_id", related_name="users", on_delete=django.db.models.deletion.PROTECT)),
        migrations.AlterField("user", "created_at", models.DateTimeField("Создано", auto_now_add=True)),
        migrations.AlterField("user", "updated_at", models.DateTimeField("Изменено", auto_now=True)),
        migrations.AlterField("user", "password", models.CharField("Пароль", max_length=128, db_column="password_hash")),
        migrations.AddConstraint("user", models.UniqueConstraint(Lower("email"), condition=~models.Q(email=""), name="user_nonempty_email_ci_unique")),
    ]
