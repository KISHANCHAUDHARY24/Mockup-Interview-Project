from django.contrib.auth.models import User
from django.db import models


class ContactMessage(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'New'
        ANSWERED = 'answered', 'Answered'

    name = models.CharField(max_length=255)
    email = models.EmailField()
    topic = models.CharField(max_length=100)
    message = models.TextField()
    privacy_agreed = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.name} - {self.topic} ({self.created_at})"
