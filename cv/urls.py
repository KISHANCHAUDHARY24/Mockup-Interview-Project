from django.urls import path

from . import views

urlpatterns = [
    path('read/', views.read, name='cv_read'),
]
