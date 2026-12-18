from django.urls import path

from . import api, views

urlpatterns = [
    path("legacy/", views.dashboard, name="legacy-dashboard"),
    path("list/", api.Dlist, name="dht-list"),
    path("post/", api.Dhtviews.as_view(), name="dht-create"),
]
