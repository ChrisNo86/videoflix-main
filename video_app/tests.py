"""Tests for the video list, the HLS conversion and the HLS endpoints."""

import shutil
import subprocess
import tempfile

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from video_app.models import Video

PASSWORD = "Secret12345"
SYNC_QUEUES = {"default": {**settings.RQ_QUEUES["default"], "ASYNC": False}}
SYNC_RQ = {"COMMIT_MODE": "auto"}
TEMP_MEDIA = tempfile.mkdtemp()


def create_sample_video_bytes():
    """Generate a short test video with FFmpeg and return its bytes."""
    with tempfile.NamedTemporaryFile(suffix=".mp4") as video_file:
        command = [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=640x360:rate=25",
            "-f", "lavfi", "-i", "sine=duration=3", "-shortest", video_file.name,
        ]
        subprocess.run(command, check=True, capture_output=True)
        return video_file.read()


@override_settings(RQ_QUEUES=SYNC_QUEUES, RQ=SYNC_RQ, MEDIA_ROOT=TEMP_MEDIA)
class VideoApiTests(APITestCase):
    """End-to-end tests from upload to HLS delivery."""

    @classmethod
    def setUpClass(cls):
        """Create the sample video once for all tests."""
        super().setUpClass()
        cls.sample_video = create_sample_video_bytes()

    @classmethod
    def tearDownClass(cls):
        """Remove generated media files."""
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        """Clear the cache and log in an active user."""
        cache.clear()
        User.objects.create_user("user@example.com", "user@example.com", PASSWORD)
        payload = {"email": "user@example.com", "password": PASSWORD}
        self.client.post(reverse("login"), payload, format="json")

    def upload_video(self, title="Test video"):
        """Create a video; the conversion runs synchronously in tests."""
        upload = SimpleUploadedFile("sample.mp4", self.sample_video, content_type="video/mp4")
        return Video.objects.create(title=title, category="Drama", video_file=upload)

    def test_upload_creates_hls_renditions_and_thumbnail(self):
        """A new video is converted to 3 resolutions and gets a thumbnail."""
        video = Video.objects.get(pk=self.upload_video().pk)
        self.assertTrue(video.is_converted)
        self.assertTrue(video.thumbnail)
        for resolution in ("480p", "720p", "1080p"):
            url = reverse("video-manifest", args=[video.id, resolution])
            self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)

    def test_video_list_returns_metadata_newest_first(self):
        """The list returns the documented fields ordered by created_at desc."""
        self.upload_video("First")
        self.upload_video("Second")
        response = self.client.get(reverse("video-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item["title"] for item in response.data], ["Second", "First"])
        expected = {"id", "created_at", "title", "description", "thumbnail_url", "category"}
        self.assertEqual(set(response.data[0].keys()), expected)
        self.assertTrue(response.data[0]["thumbnail_url"].startswith("http://"))

    def test_manifest_and_segment_are_served(self):
        """Manifest and segments are delivered with the HLS content types."""
        video = self.upload_video()
        url = reverse("video-manifest", args=[video.id, "720p"])
        manifest = self.client.get(url)
        self.assertEqual(manifest["Content-Type"], "application/vnd.apple.mpegurl")
        self.assertIn(b"000.ts", b"".join(manifest.streaming_content))
        segment = self.client.get(reverse("video-segment", args=[video.id, "720p", "000.ts"]))
        self.assertEqual(segment.status_code, status.HTTP_200_OK)
        self.assertEqual(segment["Content-Type"], "video/MP2T")

    def test_invalid_resolution_and_segment_return_404(self):
        """Unknown resolutions and invalid file names are rejected."""
        video = self.upload_video()
        bad_resolution = reverse("video-manifest", args=[video.id, "360p"])
        bad_segment = reverse("video-segment", args=[video.id, "480p", "..secret.ts"])
        self.assertEqual(self.client.get(bad_resolution).status_code, 404)
        self.assertEqual(self.client.get(bad_segment).status_code, 404)

    def test_video_endpoints_require_authentication(self):
        """Without auth cookies the endpoints return 401."""
        video = self.upload_video()
        self.client.cookies.clear()
        self.assertEqual(self.client.get(reverse("video-list")).status_code, 401)
        manifest_url = reverse("video-manifest", args=[video.id, "480p"])
        self.assertEqual(self.client.get(manifest_url).status_code, 401)

    def test_deleting_video_removes_files(self):
        """Deleting a video removes its HLS files."""
        video = self.upload_video()
        video_id = video.id
        video.delete()
        url = reverse("video-manifest", args=[video_id, "480p"])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
