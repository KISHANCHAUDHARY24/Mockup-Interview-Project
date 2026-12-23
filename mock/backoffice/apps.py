from django.contrib.admin.apps import AdminConfig


class BackofficeConfig(AdminConfig):
    """Django's admin app with our own site class (listed in INSTALLED_APPS)."""
    default_site = 'mock.backoffice.site.BackofficeSite'
