import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='EventCategory',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='изменено')),
                ('id', models.BigAutoField(db_column='category_id', primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=100, unique=True, verbose_name='название')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='автор создания')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='автор изменения')),
            ],
            options={
                'verbose_name': 'категория мероприятий',
                'verbose_name_plural': 'категории мероприятий',
                'db_table': 'event_categories',
                'ordering': ['name'],
            },
        ),
        migrations.CreateModel(
            name='Event',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='изменено')),
                ('id', models.BigAutoField(db_column='event_id', primary_key=True, serialize=False)),
                ('title', models.CharField(max_length=250, verbose_name='название')),
                ('slug', models.SlugField(allow_unicode=True, max_length=250, unique=True, verbose_name='короткое имя')),
                ('description', models.TextField(verbose_name='описание')),
                ('age_rating', models.PositiveSmallIntegerField(choices=[(0, '0+'), (6, '6+'), (12, '12+'), (16, '16+'), (18, '18+')], default=0, verbose_name='возрастное ограничение')),
                ('publish', models.DateTimeField(default=django.utils.timezone.now, verbose_name='дата публикации')),
                ('status', models.CharField(choices=[('draft', 'Черновик'), ('ready_for_review', 'Готово к проверке'), ('published', 'Опубликовано'), ('sales_stopped', 'Стоп продаж'), ('cancelled', 'Отменено'), ('completed', 'Завершено')], default='draft', max_length=20, verbose_name='статус')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='автор создания')),
                ('organizer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='events', to=settings.AUTH_USER_MODEL, verbose_name='организатор')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='автор изменения')),
                ('category', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='events', to='events.eventcategory', verbose_name='категория')),
            ],
            options={
                'verbose_name': 'мероприятие',
                'verbose_name_plural': 'мероприятия',
                'db_table': 'events',
                'ordering': ['-publish', '-pk'],
                'indexes': [models.Index(fields=['-publish'], name='events_publish_desc_idx')],
            },
        ),
    ]
