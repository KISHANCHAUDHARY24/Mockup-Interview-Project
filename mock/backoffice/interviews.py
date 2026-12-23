"""Finished interviews. Nobody can change them, and the answers (which may quote a CV) are hidden at first.

UsedQuestion is left out on purpose: its questions can name projects from a user's CV.
"""
from django.contrib import admin
from django.utils.html import format_html

from mock.models import InterviewSession


@admin.register(InterviewSession)
class InterviewSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'interview_type', 'job_role', 'verdict', 'overall_score', 'average_score', 'date')
    list_select_related = ('user',)
    list_filter = ('verdict', 'interview_type', 'date')
    search_fields = ('user__email', 'job_role')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @staticmethod
    def _shows_answers(request):
        return request.user.is_superuser and request.GET.get('answers') == '1'

    def get_fields(self, request, obj=None):
        fields = ['user', 'interview_type', 'job_role', 'verdict', 'overall_score', 'average_score', 'date']
        if request.user.is_superuser:
            fields.append('answers' if self._shows_answers(request) else 'answers_hidden')
        return fields

    def get_readonly_fields(self, request, obj=None):
        return self.get_fields(request, obj)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        if self._shows_answers(request):
            interview = self.get_object(request, object_id)
            if interview:
                self.log_change(request, interview, 'Opened the private answers.')
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.display(description='Answers')
    def answers_hidden(self, interview):
        return format_html('Hidden, because they are private. <a href="?answers=1">Show them</a>. '
                           'Your name and the time are saved in the history.')

    @admin.display(description='Answers')
    def answers(self, interview):
        return format_html('<div class="private-answers">{}</div>', interview.feedback_text)
