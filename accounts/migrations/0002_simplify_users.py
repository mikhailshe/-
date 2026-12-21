from django.db import migrations, models


def copy_names(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    alias = schema_editor.connection.alias
    for user in User.objects.using(alias).exclude(full_name="").filter(first_name="").iterator():
        User.objects.using(alias).filter(pk=user.pk).update(first_name=user.full_name[:150])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("events", "0002_simplify_events"),
    ]

    operations = [
        migrations.RunPython(copy_names),
        migrations.RemoveConstraint(model_name="user", name="user_email_ci_unique"),
        migrations.RemoveField(model_name="user", name="role"),
        migrations.RemoveField(model_name="user", name="full_name"),
        migrations.RemoveField(model_name="user", name="phone"),
        migrations.RemoveField(model_name="user", name="created_at"),
        migrations.RemoveField(model_name="user", name="updated_at"),
        migrations.RemoveField(model_name="user", name="created_by"),
        migrations.RemoveField(model_name="user", name="updated_by"),
        migrations.DeleteModel(name="Role"),
        migrations.AlterField(
            model_name="user", name="email",
            field=models.EmailField(blank=True, max_length=254, verbose_name="email address"),
        ),
    ]
