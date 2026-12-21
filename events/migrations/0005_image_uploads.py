import events.models
import events.uploads
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0004_event_created_by_event_updated_by_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='eventimage',
            name='image',
            field=models.ImageField(blank=True, help_text='JPG, PNG или WEBP до 5 МБ и 20 млн пикселей.', upload_to=events.uploads.event_image_path, validators=[events.uploads.validate_event_image], verbose_name='Файл изображения'),
        ),
        migrations.AlterField(
            model_name='eventimage',
            name='storage_key',
            field=models.CharField(blank=True, default='', help_text='Для старых изображений. При загрузке файла оставьте это поле пустым.', max_length=300, validators=[events.models.validate_image_key], verbose_name='Изображение из шаблона'),
        ),
    ]
