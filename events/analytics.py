"""Данные диаграммы и таблицы строятся по одним и тем же сеансам."""
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from .models import Event, EventSession, OrderItem

PERIODS = {"7": "7 дней", "30": "30 дней", "all": "Все даты"}


def demand_report(period="all", now=None):
    now = now or timezone.now()
    period = period if period in PERIODS else "all"
    future = EventSession.objects.filter(
        starts_at__gt=now, event__status=Event.Status.PUBLISHED, event__publish__lte=now,
    )
    until = None
    if period != "all":
        until = now + timedelta(days=int(period))
        future = future.filter(starts_at__lte=until)
    # JOIN даёт строку на каждую позицию заказа. DISTINCT нужен именно для событий и сеансов.
    active = Count("tickets__items", filter=Q(tickets__items__status__in=OrderItem.ACTIVE_STATUSES))
    groups = list(future.values("event__category_id", "event__category__name").annotate(
        events=Count("event_id", distinct=True), sessions=Count("pk", distinct=True), issued=active,
    ).order_by("-issued", "event__category__name"))
    total = {key: sum(row[key] for row in groups) for key in ("events", "sessions", "issued")}
    for row in groups:
        row["share"] = row["issued"] * 100 / total["issued"] if total["issued"] else 0
    top = (future.annotate(issued=active).filter(issued__gt=0)
           .select_related("event", "venue").prefetch_related("event__images")
           .order_by("-issued", "starts_at", "pk")[:4])
    chart = {
        "labels": [group["event__category__name"] for group in groups],
        "issued": [group["issued"] for group in groups],
        "sessions": [group["sessions"] for group in groups],
    }
    return {"periods": PERIODS, "period": period, "now": now, "until": until, "groups": groups,
            "total": total, "top": top, "chart": chart, "chart_height": 52 + 30 * len(groups)}
