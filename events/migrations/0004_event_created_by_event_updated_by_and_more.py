
import django.core.validators
import django.db.models.deletion
import django.utils.timezone
import events.models
import uuid
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0003_restore_event_categories'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='event',
            name='created_by',
            field=models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания'),
        ),
        migrations.AddField(
            model_name='event',
            name='updated_by',
            field=models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения'),
        ),
        migrations.AlterField(
            model_name='event',
            name='age_rating',
            field=models.PositiveSmallIntegerField(choices=[(0, '0+'), (6, '6+'), (12, '12+'), (16, '16+'), (18, '18+')], default=0, verbose_name='Возрастное ограничение'),
        ),
        migrations.AlterField(
            model_name='event',
            name='created_at',
            field=models.DateTimeField(auto_now_add=True, verbose_name='Создано'),
        ),
        migrations.AlterField(
            model_name='event',
            name='description',
            field=models.TextField(verbose_name='Описание'),
        ),
        migrations.AlterField(
            model_name='event',
            name='id',
            field=models.BigAutoField(db_column='event_id', primary_key=True, serialize=False, verbose_name='Код мероприятия'),
        ),
        migrations.AlterField(
            model_name='event',
            name='organizer',
            field=models.ForeignKey(db_column='organizer_id', on_delete=django.db.models.deletion.PROTECT, related_name='events', to=settings.AUTH_USER_MODEL, verbose_name='Организатор'),
        ),
        migrations.AlterField(
            model_name='event',
            name='publish',
            field=models.DateTimeField(default=django.utils.timezone.now, verbose_name='Дата публикации'),
        ),
        migrations.AlterField(
            model_name='event',
            name='slug',
            field=models.SlugField(allow_unicode=True, max_length=250, unique=True, verbose_name='Короткое имя'),
        ),
        migrations.AlterField(
            model_name='event',
            name='status',
            field=models.CharField(choices=[('draft', 'Черновик'), ('ready_for_review', 'Готово к проверке'), ('published', 'Опубликовано'), ('sales_stopped', 'Продажи остановлены'), ('cancelled', 'Отменено'), ('completed', 'Завершено')], default='draft', max_length=20, verbose_name='Статус'),
        ),
        migrations.AlterField(
            model_name='event',
            name='title',
            field=models.CharField(max_length=250, verbose_name='Название'),
        ),
        migrations.AlterField(
            model_name='event',
            name='updated_at',
            field=models.DateTimeField(auto_now=True, verbose_name='Изменено'),
        ),
        migrations.CreateModel(
            name='AuditLog',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='audit_id', primary_key=True, serialize=False, verbose_name='Код записи')),
                ('object_type', models.CharField(max_length=100, verbose_name='Тип объекта')),
                ('object_id', models.CharField(max_length=100, verbose_name='Код объекта')),
                ('action', models.CharField(choices=[('create', 'Создание'), ('update', 'Изменение'), ('delete', 'Удаление'), ('publish', 'Публикация'), ('sales_stop', 'Остановка продаж'), ('cancel', 'Отмена')], max_length=20, verbose_name='Действие')),
                ('actor', models.ForeignKey(blank=True, db_column='actor_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='audit_entries', to=settings.AUTH_USER_MODEL, verbose_name='Пользователь')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'запись журнала',
                'verbose_name_plural': 'журнал действий',
                'db_table': 'audit_log',
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.CreateModel(
            name='EventSession',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='session_id', primary_key=True, serialize=False, verbose_name='Код сеанса')),
                ('starts_at', models.DateTimeField(verbose_name='Начало')),
                ('ends_at', models.DateTimeField(verbose_name='Окончание')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('event', models.ForeignKey(db_column='event_id', on_delete=django.db.models.deletion.PROTECT, related_name='sessions', to='events.event', verbose_name='Мероприятие')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'сеанс',
                'verbose_name_plural': 'сеансы',
                'db_table': 'event_sessions',
                'ordering': ['starts_at', 'pk'],
            },
        ),
        migrations.CreateModel(
            name='Order',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='order_id', primary_key=True, serialize=False, verbose_name='Код заказа')),
                ('total_amount', models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, max_digits=10, verbose_name='Стоимость состава, ₽')),
                ('status', models.CharField(choices=[('new', 'Создан'), ('confirmed', 'Подтверждён'), ('cancelled', 'Отменён'), ('expired', 'Истёк')], default='new', max_length=20, verbose_name='Статус')),
                ('expires_at', models.DateTimeField(blank=True, null=True, verbose_name='Срок действия')),
                ('buyer', models.ForeignKey(db_column='buyer_id', on_delete=django.db.models.deletion.PROTECT, related_name='orders', to=settings.AUTH_USER_MODEL, verbose_name='Покупатель')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'заказ',
                'verbose_name_plural': 'заказы',
                'db_table': 'orders',
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.CreateModel(
            name='Ticket',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='ticket_id', primary_key=True, serialize=False, verbose_name='Код типа билета')),
                ('name', models.CharField(max_length=150, verbose_name='Название')),
                ('price', models.DecimalField(decimal_places=2, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.00'), 'Цена не может быть отрицательной.')], verbose_name='Цена, ₽')),
                ('limit_count', models.PositiveIntegerField(default=0, verbose_name='Лимит билетов')),
                ('status', models.CharField(choices=[('on_sale', 'В продаже'), ('sales_stopped', 'Продажи остановлены'), ('sold_out', 'Распродано')], default='on_sale', max_length=20, verbose_name='Статус')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('session', models.ForeignKey(db_column='session_id', on_delete=django.db.models.deletion.PROTECT, related_name='tickets', to='events.eventsession', verbose_name='Сеанс')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'тип билета',
                'verbose_name_plural': 'типы билетов',
                'db_table': 'tickets',
                'ordering': ['session__starts_at', 'name'],
            },
        ),
        migrations.CreateModel(
            name='OrderItem',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='item_id', primary_key=True, serialize=False, verbose_name='Код позиции')),
                ('ticket_code', models.UUIDField(default=uuid.uuid4, editable=False, unique=True, verbose_name='Код электронного билета')),
                ('price', models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, max_digits=10, verbose_name='Цена при выдаче, ₽')),
                ('status', models.CharField(choices=[('issued', 'Выдан'), ('used', 'Использован'), ('returned', 'Возвращён'), ('cancelled', 'Аннулирован')], default='issued', max_length=20, verbose_name='Статус')),
                ('issued_at', models.DateTimeField(default=django.utils.timezone.now, editable=False, verbose_name='Выдано')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('order', models.ForeignKey(db_column='order_id', on_delete=django.db.models.deletion.PROTECT, related_name='items', to='events.order', verbose_name='Заказ')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
                ('ticket', models.ForeignKey(db_column='ticket_id', on_delete=django.db.models.deletion.PROTECT, related_name='items', to='events.ticket', verbose_name='Тип билета')),
            ],
            options={
                'verbose_name': 'позиция заказа',
                'verbose_name_plural': 'позиции заказов',
                'db_table': 'order_items',
                'ordering': ['-issued_at', '-pk'],
            },
        ),
        migrations.AddField(
            model_name='order',
            name='tickets',
            field=models.ManyToManyField(related_name='orders', through='events.OrderItem', to='events.ticket', verbose_name='Билеты'),
        ),
        migrations.CreateModel(
            name='Venue',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='venue_id', primary_key=True, serialize=False, verbose_name='Код площадки')),
                ('name', models.CharField(max_length=200, verbose_name='Название')),
                ('address', models.CharField(max_length=300, verbose_name='Адрес')),
                ('hall_name', models.CharField(max_length=150, verbose_name='Зал')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
            ],
            options={
                'verbose_name': 'площадка',
                'verbose_name_plural': 'площадки',
                'db_table': 'venues',
                'ordering': ['name', 'hall_name'],
            },
        ),
        migrations.AddField(
            model_name='eventsession',
            name='venue',
            field=models.ForeignKey(db_column='venue_id', on_delete=django.db.models.deletion.PROTECT, related_name='sessions', to='events.venue', verbose_name='Площадка'),
        ),
        migrations.CreateModel(
            name='EventImage',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('id', models.BigAutoField(db_column='image_id', primary_key=True, serialize=False, verbose_name='Код изображения')),
                ('storage_key', models.CharField(help_text='Относительный путь в локальной статике, например events/img/hero-concert.webp.', max_length=300, validators=[events.models.validate_image_key], verbose_name='Путь изображения')),
                ('alt_text', models.CharField(max_length=250, verbose_name='Описание изображения')),
                ('is_cover', models.BooleanField(default=False, verbose_name='Обложка')),
                ('sort_order', models.PositiveIntegerField(default=0, verbose_name='Порядок')),
                ('created_by', models.ForeignKey(blank=True, db_column='created_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор создания')),
                ('event', models.ForeignKey(db_column='event_id', on_delete=django.db.models.deletion.CASCADE, related_name='images', to='events.event', verbose_name='Мероприятие')),
                ('updated_by', models.ForeignKey(blank=True, db_column='updated_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор изменения')),
                ('uploaded_by', models.ForeignKey(blank=True, db_column='uploaded_by_user_id', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='uploaded_event_images', to=settings.AUTH_USER_MODEL, verbose_name='Загрузил')),
            ],
            options={
                'verbose_name': 'изображение мероприятия',
                'verbose_name_plural': 'изображения мероприятий',
                'db_table': 'event_images',
                'ordering': ['sort_order', 'pk'],
                'constraints': [models.UniqueConstraint(condition=models.Q(('is_cover', True)), fields=('event',), name='event_single_cover'), models.CheckConstraint(condition=models.Q(('sort_order__gte', 0)), name='image_nonnegative_sort')],
            },
        ),
        migrations.AddConstraint(
            model_name='ticket',
            constraint=models.CheckConstraint(condition=models.Q(('price__gte', 0)), name='ticket_nonnegative_price'),
        ),
        migrations.AddConstraint(
            model_name='ticket',
            constraint=models.CheckConstraint(condition=models.Q(('limit_count__gte', 0)), name='ticket_nonnegative_limit'),
        ),
        migrations.AddConstraint(
            model_name='orderitem',
            constraint=models.CheckConstraint(condition=models.Q(('price__gte', 0)), name='item_nonnegative_price'),
        ),
        migrations.AddConstraint(
            model_name='order',
            constraint=models.CheckConstraint(condition=models.Q(('total_amount__gte', 0)), name='order_nonnegative_total'),
        ),
        migrations.AddConstraint(
            model_name='eventsession',
            constraint=models.CheckConstraint(condition=models.Q(('ends_at__gt', models.F('starts_at'))), name='session_end_after_start'),
        ),
    ]
