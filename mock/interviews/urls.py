from django.urls import path

from . import views

urlpatterns = [
    path('interview_form/', views.interview_form, name='interview_form'),
    path('interview_start/', views.interview_start, name='interview_start'),
    path('interview_hint/', views.interview_hint, name='interview_hint'),
    path('feedback/', views.feedback, name='feedback'),
]
