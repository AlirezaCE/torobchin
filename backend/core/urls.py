"""API routes — NO trailing slashes (Next clients fetch /api/build, and
APPEND_SLASH redirects would drop POST bodies)."""
from django.urls import path

from core import views

urlpatterns = [
    path("health", views.api_health),
    path("build", views.api_build),
    path("build/alternatives", views.api_build_alternatives),
    path("build/custom", views.api_build_custom),
    path("upgrade", views.api_upgrade),
    path("intent", views.api_intent),
    path("explain", views.api_explain),
    path("meta", views.api_meta),
    path("parts", views.api_parts),
    path("parts/<str:pid>", views.api_part_detail),
    path("admin/match", views.api_admin_match),
    # new endpoints for the rewired server pages
    path("filters", views.api_filters),
    path("about", views.api_about),
    path("admin/unmatched", views.api_admin_unmatched),
    path("admin/unknown-games", views.api_admin_unknown_games),
    path("admin/price-runs", views.api_admin_price_runs),
]
