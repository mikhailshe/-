from django.shortcuts import get_object_or_404, render
from .models import Event, EventCategory


def public_events():
    return Event.published.select_related("organizer", "category").prefetch_related(
        "images", "sessions__venue", "sessions__tickets"
    )


def event_list(request):
    events = public_events()
    categories = EventCategory.objects.filter(
        pk__in=Event.published.values("category_id")
    ).order_by("name")
    try:
        category_id = int(request.GET.get("category", ""))
    except ValueError:
        category_id = 0
    selected_category = str(category_id) if 0 < category_id <= 9223372036854775807 else ""
    if selected_category:
        events = events.filter(category_id=category_id)
    return render(request, "events/event/list.html", {
        "events": events, "categories": categories,
        "selected_category": selected_category,
    })


def event_detail(request, id):
    event = get_object_or_404(public_events(), pk=id)
    return render(request, "events/event/detail.html", {"event": event})
