from django.db import migrations, models


def copy_event_data(apps, schema_editor):
    Event = apps.get_model("events", "Event")
    alias = schema_editor.connection.alias
    for event in Event.objects.using(alias).select_related("category").iterator():
        status = "published" if event.status == "published" else "draft"
        Event.objects.using(alias).filter(pk=event.pk).update(
            category_name=event.category.name, status=status,
        )


class Migration(migrations.Migration):
    dependencies = [("events", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="event", name="category_name",
            field=models.CharField(default="", max_length=100, verbose_name="категория"),
            preserve_default=False,
        ),
        migrations.RunPython(copy_event_data),
        migrations.RemoveField(model_name="event", name="category"),
        migrations.RenameField(model_name="event", old_name="category_name", new_name="category"),
        migrations.RemoveField(model_name="event", name="created_by"),
        migrations.RemoveField(model_name="event", name="updated_by"),
        migrations.DeleteModel(name="EventCategory"),
        migrations.AlterField(
            model_name="event", name="status",
            field=models.CharField(choices=[("draft", "Черновик"), ("published", "Опубликовано")],
                                   default="draft", max_length=20, verbose_name="статус"),
        ),
    ]
