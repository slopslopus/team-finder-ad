from django.contrib import admin
from django.urls import include, path
from django.views.generic.base import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(url="/projects/list/", permanent=False)),
    path("users/", include("users.urls")),
    path("projects/", include("projects.urls")),
]

# Раздача media в режиме разработки.
try:
    from django.conf import settings
    from django.conf.urls.static import static

    if settings.DEBUG:
        urlpatterns += static(
            settings.MEDIA_URL,
            document_root=settings.MEDIA_ROOT,
        )
except Exception:
    pass
