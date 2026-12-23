from django.apps import AppConfig


class MockConfig(AppConfig):
    """The main app. The name stays `mock`: the database tables and the migrations are tied to it."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'mock'

    def ready(self):
        from mock.interviews import signals  # noqa: F401  (connects them)
