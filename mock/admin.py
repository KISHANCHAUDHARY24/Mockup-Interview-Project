from django.contrib import admin

from .models import ContactMessage, InterviewSession, UsedQuestion, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'plan', 'profession', 'experience')
    search_fields = ('full_name', 'user__email')


@admin.register(UsedQuestion)
class UsedQuestionAdmin(admin.ModelAdmin):
    list_display = ('user', 'question', 'created_at')
    search_fields = ('question', 'user__email')
    list_filter = ('created_at',)


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'topic', 'created_at')
    search_fields = ('name', 'email', 'message')
    list_filter = ('topic', 'created_at')


@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'interview_type', 'job_role', 'verdict', 'overall_score', 'average_score', 'date')
    list_filter = ('verdict', 'interview_type', 'date')
    search_fields = ('user__email', 'job_role')
