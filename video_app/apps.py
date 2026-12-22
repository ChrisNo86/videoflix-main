"""App configuration for the video app."""

from django.apps import AppConfig


class VideoAppConfig(AppConfig):
    """Register the video app and connect its signals."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "video_app"

    def ready(self):
        """Import signal handlers once the app registry is ready."""
        from video_app import signals  # noqa: F401
