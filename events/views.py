from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .models import Event, EventCategory
from .queries import BUDGET, collections, public_events, search_events


SECTIONS = {
    "schedule": ("Ближайшие сеансы", "Всё расписание"),
    "popular": ("Выбор зрителей", "Весь рейтинг"),
    "budget": ("Билеты до 1 000 ₽", "Все предложения"),
}


def home(request):
    selections = collections()
    widgets = [
        {"key": key, "title": title, "link": link, "sessions": selections[key][:4]}
        for key, (title, link) in SECTIONS.items()
    ]
    return render(request, "events/home.html", {"widgets": widgets})


def collection(request, kind):
    sessions = collections()[kind]
    return render(request, "events/collection.html", {
        "kind": kind, "title": SECTIONS[kind][0], "sessions": sessions, "budget": BUDGET,
    })


def event_list(request):
    now = timezone.now()
    query = request.GET.get("q", "").replace("\x00", "").strip()[:100]
    events = search_events(public_events(now), query, now)
    categories = EventCategory.objects.filter(
        pk__in=Event.published.filter(publish__lte=now).values("category_id")
    ).order_by("name")
    try:
        category_id = int(request.GET.get("category", ""))
    except ValueError:
        category_id = 0
    selected_category = str(category_id) if 0 < category_id <= 9223372036854775807 else ""
    if selected_category:
        events = events.filter(category_id=category_id)
    return render(request, "events/event/list.html", {
        "events": events, "categories": categories, "query": query,
        "selected_category": selected_category,
    })


def event_detail(request, id):
    event = get_object_or_404(public_events(), pk=id)
    return render(request, "events/event/detail.html", {"event": event})
