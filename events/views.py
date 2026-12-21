from datetime import timedelta
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Prefetch
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from accounts.audit import save_authors, write_audit
from .analytics import demand_report
from .forms import EventForm, FirstSessionForm
from .models import AuditLog, Event, EventCategory, EventImage, EventSession, OrderItem, Ticket
from .queries import BUDGET, collections, public_events, search_events, tickets_with_sales


SECTIONS = {
    "schedule": ("Ближайшие сеансы", "Всё расписание"),
    "popular": ("Выбор зрителей", "Весь рейтинг"),
    "budget": ("Билеты до 1 000 ₽", "Все предложения"),
}


def home(request):
    selections = collections()
    widgets = [
        {"key": key, "title": title, "link": link, "sessions": list(selections[key][:4])}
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


def visible_event(id, *, lock=False, now=None):
    if not 0 < id <= 2**63 - 1:
        from django.http import Http404
        raise Http404
    events = Event.published.filter(publish__lte=now or timezone.now())
    if lock:
        events = events.select_for_update()
    else:
        events = events.select_related("category", "organizer", "created_by", "updated_by")
    return get_object_or_404(events, pk=id)


def event_detail(request, id):
    now = timezone.now()
    event = visible_event(id, now=now)
    # Отдельно запрашиваем и прошлые показы. Они не влияют на цену будущих сеансов.
    sessions = list(event.sessions.select_related("venue").prefetch_related(
        Prefetch("tickets", queryset=tickets_with_sales().order_by("price", "pk"))))
    upcoming = [s for s in sessions if s.starts_at > now]
    archive = [s for s in reversed(sessions) if s.starts_at <= now]
    prices = [t.price for s in upcoming for t in s.tickets.all()
              if t.status == Ticket.Status.ON_SALE and t.remaining_count]
    images = [im for im in event.images.all() if im.url]
    images.sort(key=lambda im: not im.is_cover)
    return render(request, "events/event/detail.html", {
        "event": event, "images": images, "upcoming": upcoming, "archive": archive,
        "price": min(prices, default=None),
    })


def _save_event(request, form, session_form=None):
    creating = not form.instance.pk
    event = form.save(commit=False)
    if creating:
        event.organizer = request.user
        event.status = Event.Status.PUBLISHED
        event.slug = (slugify(event.title, allow_unicode=True)[:210] or "event") + "-" + uuid4().hex[:10]
    save_authors(request, event, not creating)
    event.save()
    write_audit(request, event, AuditLog.Action.CREATE if creating else AuditLog.Action.UPDATE)
    if creating:
        cover = {
            "Кино": "cinema", "Джаз": "jazz-evening", "Выставки": "art-exhibition",
            "Лекции": "space", "Театр": "theatre-evening", "Классика": "piano",
            "Экскурсии": "architecture", "Танец": "dance", "Фотография": "camera",
            "Мастер-классы": "ceramics", "Фестивали": "lake",
        }.get(event.category.name, "hero-concert")
        if request.user.has_perm("events.add_eventimage"):
            image = EventImage(event=event, is_cover=True, storage_key=f"events/img/{cover}.webp",
                               alt_text=f"Иллюстрация к событию «{event.title}»"[:250])
            save_authors(request, image, False)
            image.save()
            write_audit(request, image, AuditLog.Action.CREATE)
    if session_form and session_form.has_changed():
        data = session_form.cleaned_data
        session = EventSession(event=event, venue=data["venue"], starts_at=data["starts_at"],
                               ends_at=data["starts_at"] + timedelta(minutes=90))
        save_authors(request, session, False)
        session.save()
        write_audit(request, session, AuditLog.Action.CREATE)
        ticket = Ticket(session=session, name="Входной билет", price=data["price"], limit_count=data["limit_count"])
        save_authors(request, ticket, False)
        ticket.save()
        write_audit(request, ticket, AuditLog.Action.CREATE)
    messages.success(request, "Событие опубликовано." if creating else "Изменения сохранены.")
    return redirect(event)


@login_required(login_url="admin:login")
@permission_required("events.add_event", raise_exception=True)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def event_create(request):
    data = request.POST if request.method == "POST" else None
    form = EventForm(data)
    session_form = None
    if request.user.has_perms(["events.add_eventsession", "events.add_ticket"]):
        session_form = FirstSessionForm(data)
    if request.method == "POST":
        valid_session = session_form is None or session_form.is_valid()
        if form.is_valid() and valid_session:
            return _save_event(request, form, session_form)
    return render(request, "events/event/form.html", {"form": form, "session_form": session_form})


@login_required(login_url="admin:login")
@permission_required("events.change_event", raise_exception=True)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def event_edit(request, id):
    event = visible_event(id, lock=request.method == "POST")
    form = EventForm(request.POST if request.method == "POST" else None, instance=event)
    if request.method == "POST" and form.is_valid():
        return _save_event(request, form)
    return render(request, "events/event/form.html", {"form": form, "event": event})


@login_required(login_url="admin:login")
@permission_required("events.delete_event", raise_exception=True)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def event_delete(request, id):
    event = visible_event(id, lock=request.method == "POST")
    sessions = event.sessions.all()
    tickets = Ticket.objects.filter(session__event=event)
    has_orders = OrderItem.objects.filter(ticket__session__event=event).exists()
    if request.method == "POST" and request.POST.get("confirm") == str(id) and not has_orders:
        try:
            with transaction.atomic():
                # Снимаем только пустые тарифы выбранного события. PROTECT остаётся на уровне моделей.
                for objects, permission in [(tickets, "events.delete_ticket"),
                                            (sessions, "events.delete_eventsession"),
                                            (event.images.all(), "events.delete_eventimage")]:
                    if objects.exists() and not request.user.has_perm(permission):
                        raise PermissionDenied
                    for obj in objects:
                        write_audit(request, obj, AuditLog.Action.DELETE)
                        obj.delete()
                write_audit(request, event, AuditLog.Action.DELETE)
                event.delete()
        except ProtectedError:
            has_orders = True
        else:
            messages.success(request, f"Событие «{event.title}» удалено.")
            return redirect("events:event_list")
    return render(request, "events/event/delete.html", {
        "event": event, "has_orders": has_orders, "session_count": sessions.count(),
        "ticket_count": tickets.count(), "image_count": event.images.count(),
        "missing_confirmation": request.method == "POST" and not has_orders,
    })


def statistics(request):
    report = demand_report(request.GET.get("period", "all"))
    return render(request, "events/statistics.html", report)
