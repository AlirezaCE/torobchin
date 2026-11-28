"""URL configuration — plain JSON API, no admin site, no templates.

Unknown paths and unhandled errors answer JSON too (handler404 / handler500),
never Django's HTML pages."""
from django.urls import include, path

urlpatterns = [
    path("api/", include("core.urls")),
]

handler404 = "core.views.handler404"
handler500 = "core.views.handler500"
