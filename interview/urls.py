"""The root of all addresses. Each app lists its own in its urls.py."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('cv/', include('cv.urls')),
    path('', include('mock.urls')),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),     # old photos, only in development
]
