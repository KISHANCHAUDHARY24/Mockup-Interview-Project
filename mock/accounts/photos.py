"""Checks a profile photo and saves a small copy of it."""
import io
import logging

from django.urls import reverse
from PIL import Image, ImageOps

from mock.models import ProfilePhoto

logger = logging.getLogger(__name__)

MAX_PICTURE_SIZE = 5 * 1024 * 1024
MAX_PICTURE_PIXELS = 50_000_000     # a small file can unpack into a huge picture
PHOTO_SIDE = 400


def validate_picture(upload):
    """Return an error message, or None if the upload is a real image of acceptable size."""
    if upload.size > MAX_PICTURE_SIZE:
        return 'Profile picture must be smaller than 5 MB.'
    try:
        image = Image.open(upload)
        image.verify()
        if image.format not in ('JPEG', 'PNG', 'GIF', 'WEBP'):
            return 'Profile picture must be a JPEG, PNG, GIF or WebP image.'
        if image.width * image.height > MAX_PICTURE_PIXELS:
            return 'This picture has too many pixels. Please choose a smaller one.'
    except Exception:
        return 'The uploaded file is not a valid image.'
    finally:
        upload.seek(0)
    return None


def save_photo(user, upload):
    """Keep a small square copy. Returns False if the picture turns out to be damaged."""
    try:
        with Image.open(upload) as picture:
            picture = ImageOps.exif_transpose(picture).convert('RGBA')      # phones store the rotation separately
            photo = Image.new('RGB', picture.size, 'white')
            photo.paste(picture, mask=picture.getchannel('A'))
            photo = ImageOps.fit(photo, (PHOTO_SIDE, PHOTO_SIDE))
        data = io.BytesIO()
        photo.save(data, 'WEBP', quality=85)    # a new file: location and other hidden data are left out
    except Exception as e:
        logger.warning("Profile photo could not be read: %s", type(e).__name__)
        return False
    ProfilePhoto.objects.update_or_create(user=user, defaults={'image': data.getvalue()})
    return True


def photo_url(user):
    updated = ProfilePhoto.objects.filter(user=user).values_list('updated_at', flat=True).first()
    return f"{reverse('profile_photo')}?v={updated.timestamp():.0f}" if updated else ''
