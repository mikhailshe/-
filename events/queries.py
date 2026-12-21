"""Запросы к данным афиши. Функции возвращают QuerySet, пока не нужен результат."""
import re

from django.db import connection
from django.db.models import Count, F, Min, Prefetch, Q
from django.utils import timezone

from .models import Event, EventSession, OrderItem, Ticket


BUDGET = 1000


def tickets_with_sales():
    """Каждая позиция заказа — один билет. Возвраты не занимают места."""
    return Ticket.objects.annotate(
        taken=Count("items", filter=Q(items__status__in=OrderItem.ACTIVE_STATUSES)),
    )


def upcoming_sessions(now):
    """Цена и спрос рассчитываются для одного конкретного показа."""
    available = tickets_with_sales().filter(
        status=Ticket.Status.ON_SALE, taken__lt=F("limit_count"),
    ).order_by()
    return (
        EventSession.objects
        .filter(starts_at__gt=now, event__status=Event.Status.PUBLISHED, event__publish__lte=now)
        .annotate(
            best_price=Min("tickets__price", filter=Q(tickets__pk__in=available.values("pk"))),
            issued=Count("tickets__items", filter=Q(tickets__items__status__in=OrderItem.ACTIVE_STATUSES)),
        )
        .select_related("event__category", "venue")
        .order_by("starts_at", "pk")
    )


def collections(now=None):
    """Три полных списка. На главной представление возьмёт начало каждого."""
    sessions = (upcoming_sessions(now or timezone.now())
                .exclude(best_price__isnull=True)
                .prefetch_related("event__images"))
    return {
        "schedule": sessions,
        "popular": sessions.filter(issued__gt=0).order_by("-issued", "starts_at", "pk"),
        "budget": sessions.filter(best_price__lte=BUDGET).order_by("best_price", "starts_at", "pk"),
    }


def public_events(now=None):
    """Каталог и карточка также показывают события без доступных билетов."""
    now = now or timezone.now()
    sessions = upcoming_sessions(now).prefetch_related(
        Prefetch("tickets", queryset=tickets_with_sales().order_by("price", "pk")),
    )
    return (Event.published.filter(publish__lte=now)
            .select_related("organizer", "category")
            .prefetch_related("images", Prefetch("sessions", queryset=sessions)))


def search_events(events, query, now):
    if not query:
        return events
    # В стандартной SQLite LIKE не различает регистр только для латиницы.
    # Экранируем текст для REGEXP, чтобы скобки и точки искались буквально.
    if connection.vendor == "sqlite":
        term = re.escape(query)
        condition = (Q(title__iregex=term) | Q(description__iregex=term)
                     | Q(category__name__iregex=term)
                     | Q(sessions__starts_at__gt=now, sessions__venue__name__iregex=term))
    else:
        condition = (Q(title__icontains=query) | Q(description__icontains=query)
                     | Q(category__name__icontains=query)
                     | Q(sessions__starts_at__gt=now, sessions__venue__name__icontains=query))
    return events.filter(condition).distinct()
