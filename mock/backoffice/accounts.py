from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from mock.models import UserProfile

admin.site.unregister(User)


@admin.register(User)
class AccountAdmin(UserAdmin):
    """To block somebody, untick "Active": they are logged out at once and cannot log in again."""
    list_display = ('username', 'first_name', 'last_name', 'is_active', 'is_staff', 'date_joined', 'last_login')
    ordering = ('-date_joined',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'user', 'plan', 'profession', 'experience')
    list_select_related = ('user',)
    search_fields = ('full_name', 'user__email')
    fields = ('user', 'full_name', 'plan', 'phone', 'location', 'profession', 'experience', 'bio',
              'email_notifications', 'practice_reminders', 'score_updates', 'interview_day', 'interview_count')
    readonly_fields = ('user', 'interview_day')

    def has_add_permission(self, request):
        return False        # every account gets its profile by itself
