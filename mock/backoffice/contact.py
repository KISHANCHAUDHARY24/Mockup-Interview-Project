from django.contrib import admin

from mock.models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    """Only the status can be changed. What people wrote stays as they wrote it."""
    list_display = ('name', 'email', 'topic', 'status', 'created_at')
    list_editable = ('status',)
    list_filter = ('status', 'topic', 'created_at')
    search_fields = ('name', 'email', 'message')
    ordering = ('-created_at',)
    actions = ('mark_answered',)
    fields = ('status', 'name', 'email', 'topic', 'message', 'created_at', 'user')
    readonly_fields = ('name', 'email', 'topic', 'message', 'created_at', 'user')

    def has_add_permission(self, request):
        return False

    @admin.action(description='Mark selected messages as answered', permissions=['change'])
    def mark_answered(self, request, queryset):
        count = queryset.update(status=ContactMessage.Status.ANSWERED)
        self.message_user(request, f'{count} marked as answered.')
