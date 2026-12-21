import uuid
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone
from .models import Event, Order, OrderItem, Ticket


def validate_item(item):
    previous = OrderItem.objects.filter(pk=item.pk).first() if item.pk else None
    if previous and any(getattr(previous, field) != getattr(item, field) for field in ("order_id", "ticket_id", "ticket_code", "price", "issued_at")):
        raise ValidationError("Заказ, тип билета, код, цена и время выдачи сохранённой позиции не изменяются.")
    if not item.order_id or not item.ticket_id:
        return
    is_activation = previous is None or previous.status not in OrderItem.ACTIVE_STATUSES and item.status in OrderItem.ACTIVE_STATUSES
    if not is_activation:
        return
    order = Order.objects.get(pk=item.order_id)
    ticket = Ticket.objects.select_related("session__event").get(pk=item.ticket_id)
    if order.status in (Order.Status.CANCELLED, Order.Status.EXPIRED) or order.expires_at and order.expires_at <= timezone.now():
        raise ValidationError("Нельзя выдавать билет для отменённого или истёкшего заказа.")
    if ticket.session.event.status != Event.Status.PUBLISHED:
        raise ValidationError("Выдача разрешена только для опубликованного мероприятия.")
    if ticket.status != Ticket.Status.ON_SALE:
        raise ValidationError("Этот тип билета сейчас не продаётся.")
    active = ticket.items.filter(status__in=OrderItem.ACTIVE_STATUSES).exclude(pk=item.pk).count()
    if active >= ticket.limit_count:
        raise ValidationError("Свободные билеты этого типа закончились.")


def save_ticket(ticket, *args, **kwargs):
    with transaction.atomic():
        event_id = ticket.session.event_id
        event = Event.objects.select_for_update().get(pk=event_id)
        if ticket.pk:
            Ticket.objects.select_for_update().get(pk=ticket.pk)
        ticket.full_clean()
        active = ticket.sold_count
        if ticket.status == Ticket.Status.ON_SALE and active >= ticket.limit_count:
            ticket.status = Ticket.Status.SOLD_OUT
        elif ticket.status == Ticket.Status.SOLD_OUT and active < ticket.limit_count and event.status == Event.Status.PUBLISHED:
            ticket.status = Ticket.Status.ON_SALE
        return models.Model.save(ticket, *args, **kwargs)


def save_order(order, *args, **kwargs):
    with transaction.atomic():
        if order.pk:
            Order.objects.select_for_update().get(pk=order.pk)
            order.total_amount = order.items.aggregate(total=Sum("price"))["total"] or Decimal("0.00")
        else:
            order.total_amount = Decimal("0.00")
        order.full_clean()
        return models.Model.save(order, *args, **kwargs)


def save_item(item, *args, **kwargs):
    with transaction.atomic():
        if not item.order_id or not item.ticket_id:
            raise ValidationError("Укажите сохранённые заказ и тип билета.")
        order = Order.objects.select_for_update().get(pk=item.order_id)
        event_id = Ticket.objects.values_list("session__event_id", flat=True).get(pk=item.ticket_id)
        event = Event.objects.select_for_update().get(pk=event_id)
        ticket = Ticket.objects.select_for_update(of=("self",)).select_related("session").get(pk=item.ticket_id)
        if ticket.session.event_id != event.pk:
            raise ValidationError("Сеанс типа билета изменился. Обновите форму и повторите сохранение.")
        if item._state.adding:
            item.price = ticket.price
            item.ticket_code = uuid.uuid4()
            item.issued_at = timezone.now()
        item.full_clean()
        result = models.Model.save(item, *args, **kwargs)
        total = order.items.aggregate(total=Sum("price"))["total"] or Decimal("0.00")
        if total > Decimal("99999999.99"):
            raise ValidationError("Стоимость заказа превышает допустимую сумму.")
        Order.objects.filter(pk=order.pk).update(total_amount=total, updated_at=timezone.now())
        order.total_amount = total
        item.order = order
        active = ticket.items.filter(status__in=OrderItem.ACTIVE_STATUSES).count()
        status = ticket.status
        if status == Ticket.Status.ON_SALE and active >= ticket.limit_count:
            status = Ticket.Status.SOLD_OUT
        elif status == Ticket.Status.SOLD_OUT and active < ticket.limit_count and event.status == Event.Status.PUBLISHED:
            status = Ticket.Status.ON_SALE
        if status != ticket.status:
            # Строка уже заблокирована, состояние проверено. В отличие от
            # QuerySet.update(), save посылает post_save для истории билета.
            ticket.status = status
            ticket._change_reason = "Пересчёт остатка билетов"
            models.Model.save(ticket, update_fields=("status", "updated_at"))
            del ticket._change_reason
        item.ticket = ticket
        return result
