"""Static file links that change when the file changes, so browsers never use an old saved copy."""
import hashlib
import os
from functools import lru_cache

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.exceptions import SuspiciousFileOperation
from whitenoise.storage import CompressedStaticFilesStorage


@lru_cache(maxsize=1024)
def _version(path, modified):
    with open(path, 'rb') as file:
        return hashlib.md5(file.read(), usedforsecurity=False).hexdigest()[:8]


class VersionedStaticFilesStorage(CompressedStaticFilesStorage):
    """`{% static 'a.css' %}` gives /static/a.css?v=<hash of the content>; a missing file gets no version."""

    def url(self, name):
        url = super().url(name)
        try:
            path = finders.find(name) if settings.DEBUG else self.path(name)
        except SuspiciousFileOperation:   # a link such as '../x.css' must not break the whole page
            return url
        if not path or not os.path.isfile(path):
            return url
        return f'{url}?v={_version(path, os.path.getmtime(path))}'
