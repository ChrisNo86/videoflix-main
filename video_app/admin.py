"""Admin configuration to upload and manage videos."""

from django.contrib import admin

from video_app.models import Video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    """Admin view for videos; uploads start the HLS conversion automatically."""

    list_display = ["id", "title", "category", "is_converted", "created_at"]
    list_filter = ["category", "is_converted", "created_at"]
    search_fields = ["title", "description", "category"]
    readonly_fields = ["is_converted", "created_at"]
