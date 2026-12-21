import django.core.validators
import django.db.models.deletion
import django.utils.timezone
import simple_history.models
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


def initial_versions(apps, schema_editor):
    """Начальные снимки только для данных, существовавших до этой миграции."""
    alias = schema_editor.connection.alias
    now = django.utils.timezone.now()
    for name in ("Event", "EventSession", "Ticket"):
        source = apps.get_model("events", name)
        history = apps.get_model("events", "Historical" + name)
        rows = source.objects.using(alias).order_by("pk").values().iterator(chunk_size=200)
        batch = []
        for row in rows:
            batch.append(history(
                **row, history_date=now, history_type="+",
                history_change_reason="Начальная версия при подключении истории",
            ))
            if len(batch) == 200:
                history.objects.using(alias).bulk_create(batch)
                batch.clear()
        if batch:
            history.objects.using(alias).bulk_create(batch)


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0005_image_uploads'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='HistoricalEvent',
            fields=[
                ('created_at', models.DateTimeField(blank=True, editable=False, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(blank=True, editable=False, verbose_name='Изменено')),
                ('id', models.BigIntegerField(blank=True, db_column='event_id', db_index=True, verbose_name='Код мероприятия')),
                ('title', models.CharField(max_length=250, verbose_name='Название')),
                ('slug', models.SlugField(allow_unicode=True, max_length=250, verbose_name='Короткое имя')),
                ('description', models.TextField(verbose_name='Описание')),
                ('age_rating', models.PositiveSmallIntegerField(choices=[(0, '0+'), (6, '6+'), (12, '12+'), (16, '16+'), (18, '18+')], default=0, verbose_name='Возрастное ограничение')),
                ('publish', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Дата публикации')),
                ('status', models.CharField(choices=[('draft', 'Черновик'), ('ready_for_review', 'Готово к проверке'), ('published', 'Опубликовано'), ('sales_stopped', 'Продажи остановлены'), ('cancelled', 'Отменено'), ('completed', 'Завершено')], default='draft', max_length=20, verbose_name='Статус')),
                ('history_id', models.AutoField(primary_key=True, serialize=False)),
                ('history_date', models.DateTimeField(db_index=True)),
                ('history_change_reason', models.CharField(max_length=100, null=True)),
                ('history_type', models.CharField(choices=[('+', 'Created'), ('~', 'Changed'), ('-', 'Deleted')], max_length=1)),
                ('category', models.ForeignKey(blank=True, db_column='category_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='events.eventcategory', verbose_name='Категория')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('history_user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('organizer', models.ForeignKey(blank=True, db_column='organizer_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Организатор')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'historical мероприятие',
                'verbose_name_plural': 'historical мероприятия',
                'ordering': ('-history_date', '-history_id'),
                'get_latest_by': ('history_date', 'history_id'),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.CreateModel(
            name='HistoricalEventSession',
            fields=[
                ('created_at', models.DateTimeField(blank=True, editable=False, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(blank=True, editable=False, verbose_name='Изменено')),
                ('id', models.BigIntegerField(blank=True, db_column='session_id', db_index=True, verbose_name='Код сеанса')),
                ('starts_at', models.DateTimeField(verbose_name='Начало')),
                ('ends_at', models.DateTimeField(verbose_name='Окончание')),
                ('history_id', models.AutoField(primary_key=True, serialize=False)),
                ('history_date', models.DateTimeField(db_index=True)),
                ('history_change_reason', models.CharField(max_length=100, null=True)),
                ('history_type', models.CharField(choices=[('+', 'Created'), ('~', 'Changed'), ('-', 'Deleted')], max_length=1)),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('event', models.ForeignKey(blank=True, db_column='event_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='events.event', verbose_name='Мероприятие')),
                ('history_user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
                ('venue', models.ForeignKey(blank=True, db_column='venue_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='events.venue', verbose_name='Площадка')),
            ],
            options={
                'verbose_name': 'historical сеанс',
                'verbose_name_plural': 'historical сеансы',
                'ordering': ('-history_date', '-history_id'),
                'get_latest_by': ('history_date', 'history_id'),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.CreateModel(
            name='HistoricalTicket',
            fields=[
                ('created_at', models.DateTimeField(blank=True, editable=False, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(blank=True, editable=False, verbose_name='Изменено')),
                ('id', models.BigIntegerField(blank=True, db_column='ticket_id', db_index=True, verbose_name='Код типа билета')),
                ('name', models.CharField(max_length=150, verbose_name='Название')),
                ('price', models.DecimalField(decimal_places=2, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.00'), 'Цена не может быть отрицательной.')], verbose_name='Цена, ₽')),
                ('limit_count', models.PositiveIntegerField(default=0, verbose_name='Лимит билетов')),
                ('status', models.CharField(choices=[('on_sale', 'В продаже'), ('sales_stopped', 'Продажи остановлены'), ('sold_out', 'Распродано')], default='on_sale', max_length=20, verbose_name='Статус')),
                ('history_id', models.AutoField(primary_key=True, serialize=False)),
                ('history_date', models.DateTimeField(db_index=True)),
                ('history_change_reason', models.CharField(max_length=100, null=True)),
                ('history_type', models.CharField(choices=[('+', 'Created'), ('~', 'Changed'), ('-', 'Deleted')], max_length=1)),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('history_user', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('session', models.ForeignKey(blank=True, db_column='session_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='events.eventsession', verbose_name='Сеанс')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', db_constraint=False, null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'historical тип билета',
                'verbose_name_plural': 'historical типы билетов',
                'ordering': ('-history_date', '-history_id'),
                'get_latest_by': ('history_date', 'history_id'),
            },
            bases=(simple_history.models.HistoricalChanges, models.Model),
        ),
        migrations.RunPython(initial_versions, migrations.RunPython.noop),
    ]
