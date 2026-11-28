"""URL configuration — plain JSON API, no admin site, no templates."""
from django.urls import include, path

urlpatterns = [
    path("api/", include("core.urls")),
]
