from django.urls import path
from . import views

app_name = "events"
urlpatterns = [
    path("", views.event_list, name="event_list"),
    path("schedule/", views.collection, {"kind": "schedule"}, name="schedule"),
    path("popular/", views.collection, {"kind": "popular"}, name="popular"),
    path("budget/", views.collection, {"kind": "budget"}, name="budget"),
    path("<int:id>/", views.event_detail, name="event_detail"),
]
