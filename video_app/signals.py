"""Signals that start the HLS conversion and keep files and cache in sync."""

import django_rq
from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from video_app.models import Video
from video_app.tasks import process_video
from video_app.utils import clear_video_list_cache, delete_video_files


@receiver(post_save, sender=Video)
def handle_video_saved(sender, instance, created, **kwargs):
    """Queue the HLS conversion for new videos and refresh the cache."""
    if created:
        queue = django_rq.get_queue("default")
        queue.enqueue(process_video, instance.id, job_timeout=settings.VIDEO_JOB_TIMEOUT)
    clear_video_list_cache()


@receiver(post_delete, sender=Video)
def handle_video_deleted(sender, instance, **kwargs):
    """Delete all files of a removed video and refresh the cache."""
    delete_video_files(instance)
    clear_video_list_cache()
