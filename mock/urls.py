"""All addresses of the main app. Each area lists its own."""
from django.urls import include, path

urlpatterns = [
    path('', include('mock.core.urls')),
    path('', include('mock.pages.urls')),
    path('', include('mock.accounts.urls')),
    path('', include('mock.interviews.urls')),
]
