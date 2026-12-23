from django.contrib.auth.models import User
from django.db import models


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    full_name = models.CharField(max_length=255)
    dark_mode = models.BooleanField(default=False)
    plan = models.CharField(max_length=50, default='Free Plan')
    phone = models.CharField(max_length=20, blank=True, null=True)
    location = models.CharField(max_length=100, blank=True, null=True)
    profession = models.CharField(max_length=100, blank=True, null=True)
    experience = models.CharField(max_length=10, blank=True, null=True)
    bio = models.TextField(blank=True, null=True)
    # Not used any more: photos are in ProfilePhoto.
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    email_notifications = models.BooleanField(default=True)
    practice_reminders = models.BooleanField(default=False)
    score_updates = models.BooleanField(default=True)
    # Google's permanent account ID, set once the user has signed in with Google
    google_id = models.CharField(max_length=255, unique=True, null=True, blank=True, editable=False)
    # Interviews started on the last active day (limits.py).
    interview_day = models.DateField(null=True, blank=True)
    interview_count = models.PositiveIntegerField(default=0, db_default=0)

    def __str__(self):
        return self.full_name


class ProfilePhoto(models.Model):
    """A small copy of the profile photo, kept in the database because hosting disks are often temporary."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='photo')
    image = models.BinaryField()        # WebP
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Photo of {self.user}"
