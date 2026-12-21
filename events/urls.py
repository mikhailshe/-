from django.urls import path
from . import views

app_name = "events"
urlpatterns = [
    path("", views.event_list, name="event_list"),
    path("schedule/", views.collection, {"kind": "schedule"}, name="schedule"),
    path("popular/", views.collection, {"kind": "popular"}, name="popular"),
    path("budget/", views.collection, {"kind": "budget"}, name="budget"),
    path("stats/", views.statistics, name="statistics"),
    path("new/", views.event_create, name="event_create"),
    path("<int:id>/edit/", views.event_edit, name="event_edit"),
    path("<int:id>/delete/", views.event_delete, name="event_delete"),
    path("<int:id>/", views.event_detail, name="event_detail"),
]
