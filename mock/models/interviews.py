from django.contrib.auth.models import User
from django.db import models

from mock.interviews.scoring import VERDICTS


class UsedQuestion(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    question = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'question']


class InterviewSession(models.Model):
    """One completed mock interview, saved for logged-in users."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='interview_sessions')
    job_role = models.CharField(max_length=100, blank=True)
    interview_type = models.CharField(max_length=100)
    date = models.DateTimeField(auto_now_add=True, db_index=True)
    overall_score = models.FloatField()
    average_score = models.FloatField()
    feedback_text = models.TextField()
    # Per-question breakdown: question, response, feedback, score, sub-scores
    question_data = models.JSONField(default=list)
    # Final verdict and the report behind it (scoring.build_report + written summary).
    # Empty for interviews saved before verdicts existed.
    verdict = models.CharField(max_length=20, blank=True, default='', choices=list(VERDICTS.items()))
    report = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"{self.user} - {self.interview_type} ({self.overall_score}%)"
