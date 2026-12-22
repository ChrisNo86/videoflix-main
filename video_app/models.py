"""Database model for uploaded videos."""

from django.db import models


class Video(models.Model):
    """A video that is converted to HLS streams in several resolutions."""

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100)
    video_file = models.FileField(upload_to="videos/originals/")
    thumbnail = models.ImageField(
        upload_to="thumbnails/",
        blank=True,
        help_text="Optional. A frame of the video is used if left empty.",
    )
    is_converted = models.BooleanField(
        default=False, help_text="Set automatically when the HLS conversion has finished."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        """Return the video title."""
        return self.title
