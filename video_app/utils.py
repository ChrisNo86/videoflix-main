"""Helpers for HLS conversion with FFmpeg, thumbnails, file paths and caching."""

import re
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.cache import cache

RESOLUTIONS = {"480p": 480, "720p": 720, "1080p": 1080}
MANIFEST_NAME = "index.m3u8"
SEGMENT_PATTERN = re.compile(r"^\d{3,5}\.ts$")
VIDEO_LIST_CACHE_KEY = "video_list"


def get_hls_root(video_id):
    """Return the folder that holds all HLS renditions of a video."""
    return Path(settings.MEDIA_ROOT) / "hls" / str(video_id)


def get_hls_directory(video_id, resolution):
    """Return the folder of one HLS rendition of a video."""
    return get_hls_root(video_id) / resolution


def build_hls_command(source_path, output_dir, height):
    """Return the FFmpeg command that writes an HLS rendition of a video."""
    return [
        "ffmpeg", "-y", "-i", str(source_path),
        "-vf", f"scale=-2:{height}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-ac", "2",
        "-hls_time", "6", "-hls_playlist_type", "vod",
        "-hls_segment_filename", str(output_dir / "%03d.ts"),
        str(output_dir / MANIFEST_NAME),
    ]


def convert_to_hls(source_path, video_id, resolution):
    """Convert a video into one HLS rendition (index.m3u8 plus .ts segments)."""
    output_dir = get_hls_directory(video_id, resolution)
    output_dir.mkdir(parents=True, exist_ok=True)
    command = build_hls_command(source_path, output_dir, RESOLUTIONS[resolution])
    subprocess.run(command, check=True, capture_output=True)


def create_thumbnail_file(source_path, target_path):
    """Extract a representative frame of a video as JPEG thumbnail."""
    command = [
        "ffmpeg", "-y", "-i", str(source_path),
        "-vf", "thumbnail,scale=640:-2", "-frames:v", "1", str(target_path),
    ]
    subprocess.run(command, check=True, capture_output=True)


def get_hls_file_path(video_id, resolution, file_name):
    """Return the path of an existing HLS file or None if invalid or missing."""
    if resolution not in RESOLUTIONS:
        return None
    if file_name != MANIFEST_NAME and not SEGMENT_PATTERN.match(file_name):
        return None
    file_path = get_hls_directory(video_id, resolution) / file_name
    return file_path if file_path.is_file() else None


def delete_video_files(video):
    """Remove the original file, the thumbnail and all HLS files of a video."""
    for field_file in (video.video_file, video.thumbnail):
        if field_file:
            field_file.delete(save=False)
    shutil.rmtree(get_hls_root(video.id), ignore_errors=True)


def clear_video_list_cache():
    """Invalidate all cached video lists."""
    cache.delete_pattern(f"{VIDEO_LIST_CACHE_KEY}*")


def get_video_list_cache_key(request):
    """Return the cache key of the video list for the requesting host."""
    return f"{VIDEO_LIST_CACHE_KEY}:{request.get_host()}"
