import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def restore_categories(apps, schema_editor):
    Event = apps.get_model("events", "Event")
    Category = apps.get_model("events", "EventCategory")
    alias = schema_editor.connection.alias
    for name in Event.objects.using(alias).values_list("category", flat=True).distinct():
        category = Category.objects.using(alias).get_or_create(name=name or "Без категории")[0]
        Event.objects.using(alias).filter(category=name).update(category_ref_id=category.pk)
    if Event.objects.using(alias).filter(category_ref_id__isnull=True).exists():
        raise RuntimeError("Не удалось восстановить категорию каждого мероприятия; обновление отменено.")


class Migration(migrations.Migration):
    dependencies = [("events", "0002_simplify_events"), ("accounts", "0003_restore_profiles_and_roles")]
    operations = [
        migrations.CreateModel(
            name="EventCategory",
            fields=[
                ("id", models.BigAutoField("Код категории", primary_key=True, serialize=False, db_column="category_id")),
                ("name", models.CharField("Название", max_length=100, unique=True)),
                ("created_at", models.DateTimeField("Создано", auto_now_add=True)),
                ("updated_at", models.DateTimeField("Изменено", auto_now=True)),
                ("created_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор создания", null=True, blank=True, db_column="created_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
                ("updated_by", models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Автор изменения", null=True, blank=True, db_column="updated_by_user_id", related_name="+", on_delete=django.db.models.deletion.SET_NULL)),
            ],
            options={"db_table": "event_categories", "verbose_name": "категория мероприятий", "verbose_name_plural": "категории мероприятий", "ordering": ["name"]},
        ),
        migrations.AddField("event", "category_ref", models.ForeignKey("events.eventcategory", verbose_name="Категория", null=True, related_name="events", on_delete=django.db.models.deletion.PROTECT)),
        migrations.RunPython(restore_categories, migrations.RunPython.noop),
        migrations.RemoveField("event", "category"),
        migrations.RenameField("event", "category_ref", "category"),
        migrations.AlterField("event", "category", models.ForeignKey("events.eventcategory", verbose_name="Категория", db_column="category_id", related_name="events", on_delete=django.db.models.deletion.PROTECT)),
    ]
