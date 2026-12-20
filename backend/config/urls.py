from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView


def spa_index(request, *args, **kwargs):
    """Serve the built React app for client-side routes in production builds."""
    index = settings.FRONTEND_DIST_DIR / "index.html"
    if not index.is_file():
        raise Http404("Frontend build not found. Run `npm run build` in frontend/ or use the Vite dev server.")
    return FileResponse(index.open("rb"), content_type="text/html")


api_patterns = [
    path("", include("apps.accounts.urls")),
    path("", include("apps.businesses.urls")),
    path("", include("apps.conversations.urls")),
    path("", include("apps.agents.urls")),
    path("", include("apps.evidence.urls")),
    path("", include("apps.finance.urls")),
    path("", include("apps.requirements.urls")),
    path("", include("apps.tasks.urls")),
    path("", include("apps.reports.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.integrations.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.accessibility.urls")),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api_patterns)),
    re_path(r"^(?!api/|admin/|static/).*$", spa_index, name="spa"),
]
