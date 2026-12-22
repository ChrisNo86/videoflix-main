"""Background jobs (Django RQ) that convert uploaded videos to HLS."""

import logging
import tempfile
from pathlib import Path

from django.core.files import File

from video_app.models import Video
from video_app.utils import RESOLUTIONS, convert_to_hls, create_thumbnail_file

logger = logging.getLogger(__name__)


def attach_generated_thumbnail(video):
    """Create a thumbnail from the video and store it on the model."""
    with tempfile.TemporaryDirectory() as temp_dir:
        thumbnail_path = Path(temp_dir) / f"video_{video.id}.jpg"
        create_thumbnail_file(video.video_file.path, thumbnail_path)
        with thumbnail_path.open("rb") as thumbnail_file:
            video.thumbnail.save(thumbnail_path.name, File(thumbnail_file), save=False)


def process_video(video_id):
    """Convert a video to all HLS resolutions and create a missing thumbnail."""
    video = Video.objects.get(pk=video_id)
    for resolution in RESOLUTIONS:
        logger.info("Converting video %s to %s", video_id, resolution)
        convert_to_hls(video.video_file.path, video.id, resolution)
    if not video.thumbnail:
        attach_generated_thumbnail(video)
    video.is_converted = True
    video.save(update_fields=["thumbnail", "is_converted"])
    logger.info("Video %s converted", video_id)
