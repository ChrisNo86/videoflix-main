"""API views for the video list and the HLS manifests and segments."""

from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from video_app.api.serializers import VideoSerializer
from video_app.models import Video
from video_app.utils import MANIFEST_NAME, get_hls_file_path, get_video_list_cache_key


class VideoListView(APIView):
    """Return all converted videos, newest first (cached in Redis)."""

    def get(self, request):
        """Serve the video list from the cache or the database."""
        cache_key = get_video_list_cache_key(request)
        video_data = cache.get(cache_key)
        if video_data is None:
            videos = Video.objects.filter(is_converted=True)
            video_data = VideoSerializer(videos, many=True, context={"request": request}).data
            cache.set(cache_key, video_data, settings.CACHE_TTL)
        return Response(video_data, status=status.HTTP_200_OK)


class HLSManifestView(APIView):
    """Return the HLS playlist of a video in the requested resolution."""

    def get(self, request, movie_id, resolution):
        """Stream index.m3u8 or return 404."""
        file_path = get_hls_file_path(movie_id, resolution, MANIFEST_NAME)
        if file_path is None:
            detail = {"detail": "Video or manifest not found."}
            return Response(detail, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(file_path.open("rb"), content_type="application/vnd.apple.mpegurl")


class HLSSegmentView(APIView):
    """Return a single HLS video segment of a video."""

    def get(self, request, movie_id, resolution, segment):
        """Stream the .ts segment or return 404."""
        file_path = get_hls_file_path(movie_id, resolution, segment)
        if file_path is None:
            detail = {"detail": "Video or segment not found."}
            return Response(detail, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(file_path.open("rb"), content_type="video/MP2T")
