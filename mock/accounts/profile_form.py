"""Checks the profile form. Every message belongs to one field, because the page shows it there."""
import re

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

EXPERIENCE_CHOICES = ('0-1', '2-3', '4-5', '6-10', '10+')
TEXT_FIELDS = ('full_name', 'email', 'phone', 'location', 'profession', 'bio')


def clean_profile(post, user):
    """Returns (data, errors). `errors` is {field: [message]} and empty when everything is fine."""
    data = {name: post.get(name, '').strip() for name in TEXT_FIELDS}
    data['experience'] = post.get('experience', '')
    errors = {}
    if not 2 <= len(data['full_name']) <= 255:
        errors['full_name'] = ['Full name must be between 2 and 255 characters']
    try:
        validate_email(data['email'])
        if User.objects.filter(email__iexact=data['email']).exclude(id=user.id).exists():
            errors['email'] = ['This email is already in use']
    except ValidationError:
        errors['email'] = ['Please enter a valid email address']
    if data['phone']:
        data['phone'] = re.sub(r'[\s\-()]', '', data['phone'])
        if not re.match(r'^\+?\d{9,15}$', data['phone']):
            errors['phone'] = ['Please enter a valid phone number']
    if data['experience'] not in EXPERIENCE_CHOICES:
        errors['experience'] = ['Invalid experience level']
    if len(data['location']) > 100:
        errors['location'] = ['Location must be under 100 characters']
    if len(data['profession']) > 100:
        errors['profession'] = ['Position must be under 100 characters']
    if len(data['bio']) > 2000:
        errors['bio'] = ['Bio must be under 2000 characters']
    return data, errors
