"""URL routes for video endpoints."""

from django.urls import path

from video_app.api.views import HLSManifestView, HLSSegmentView, VideoListView

urlpatterns = [
    path("video/", VideoListView.as_view(), name="video-list"),
    path(
        "video/<int:movie_id>/<str:resolution>/index.m3u8",
        HLSManifestView.as_view(),
        name="video-manifest",
    ),
    path(
        "video/<int:movie_id>/<str:resolution>/<str:segment>/",
        HLSSegmentView.as_view(),
        name="video-segment",
    ),
    path(
        "video/<int:movie_id>/<str:resolution>/<str:segment>",
        HLSSegmentView.as_view(),
        name="video-segment-no-slash",
    ),
]
