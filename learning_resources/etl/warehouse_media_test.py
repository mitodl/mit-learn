"""Tests for the warehouse-pull youtube and podcast loading"""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from learning_resources.constants import (
    CC_LICENSES_URL,
    OCW_DEFAULT_LICENSE,
    LearningResourceRelationTypes,
    LearningResourceType,
    PlatformType,
)
from learning_resources.etl import shadow, warehouse_media
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.exceptions import ExtractException
from learning_resources.etl.ownership import Pipeline, writing_as
from learning_resources.factories import (
    ContentFileFactory,
    ETLSourceOwnershipFactory,
    LearningResourceOfferorFactory,
    LearningResourcePlatformFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
    VideoChannelFactory,
    VideoPlaylistFactory,
)
from learning_resources.models import (
    ContentFile,
    ETLSourceOwnership,
    LearningResource,
    VideoChannel,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def platforms():
    """Create the platforms the loaders look up"""
    return [
        LearningResourcePlatformFactory.create(code=code)
        for code in (PlatformType.youtube.name, PlatformType.podcast.name)
    ]


@pytest.fixture(autouse=True)
def mock_search(mocker):
    """Mock out the search index tasks and the topic lookup"""
    mocker.patch("learning_resources_search.plugins.get_similar_topics_qdrant")
    return SimpleNamespace(
        upsert=mocker.patch("learning_resources_search.tasks.upsert_learning_resource"),
        deindex=mocker.patch("learning_resources_search.tasks.deindex_document"),
        bulk_deindex=mocker.patch(
            "learning_resources_search.tasks.bulk_deindex_learning_resources"
        ),
    )


@pytest.fixture
def warehouse_owns_youtube():
    """Name the warehouse as the owner of the youtube pairs"""
    for resource_type in (
        LearningResourceType.video_playlist.name,
        LearningResourceType.video.name,
    ):
        ETLSourceOwnershipFactory.create(
            etl_source=ETLSource.youtube.name,
            resource_type=resource_type,
            owner=Pipeline.WAREHOUSE,
        )


@pytest.fixture
def warehouse_owns_podcasts():
    """Name the warehouse as the owner of the podcast pairs"""
    for resource_type in (
        LearningResourceType.podcast.name,
        LearningResourceType.podcast_episode.name,
    ):
        ETLSourceOwnershipFactory.create(
            etl_source=ETLSource.podcast.name,
            resource_type=resource_type,
            owner=Pipeline.WAREHOUSE,
        )


def channel_row(channel_id="UC-mitx"):
    """Row of integrations__learn__youtube_channels"""
    return {
        "channel_id": channel_id,
        "title": f"Channel {channel_id}",
        "offered_by": "mitx",
        "etl_source": "youtube",
        "published": 1,
        "dlt_load_id": "1759300000.1",
    }


def playlist_row(readable_id="PL-one", channel_id="UC-mitx", **overrides):
    """Row of integrations__learn__youtube_playlists"""
    return {
        "readable_id": readable_id,
        "channel_id": channel_id,
        "title": f"Playlist {readable_id}",
        "url": f"https://www.youtube.com/playlist?list={readable_id}",
        "image_url": "https://i.ytimg.com/vi/abc/hqdefault.jpg",
        "image_alt": f"Playlist {readable_id}",
        "offered_by": "mitx",
        "create_videos": 1,
        "etl_source": "youtube",
        "platform": "youtube",
        "resource_type": "video_playlist",
        "availability": "anytime",
        "published": 1,
        "dlt_load_id": "1759300000.1",
        **overrides,
    }


def video_row(readable_id="vid-1", **overrides):
    """Row of integrations__learn__youtube_videos"""
    return {
        "readable_id": readable_id,
        "youtube_id": readable_id,
        "title": f"Video {readable_id}",
        "description_raw": (
            "About <b>the</b> video.<script>x()</script>\n"
            "License: Creative Commons BY-NC-SA\n"
            "More at https://ocw.mit.edu"
        ),
        "url": f"https://www.youtube.com/watch?v={readable_id}",
        "image_url": f"https://i.ytimg.com/vi/{readable_id}/hqdefault.jpg",
        "last_modified": "2024-05-01T12:00:00Z",
        "duration": "PT1H2M3S",
        "etl_source": "youtube",
        "platform": "youtube",
        "resource_type": "video",
        "availability": "anytime",
        "published": 1,
        **overrides,
    }


def membership_row(playlist, video, position):
    """Row of integrations__learn__youtube_playlist_videos"""
    return {
        "playlist_readable_id": playlist,
        "video_readable_id": video,
        "position": position,
    }


def podcast_row(readable_id="feeds.example.com/mit/", **overrides):
    """Row of integrations__learn__podcasts"""
    return {
        "readable_id": readable_id,
        "title": "MIT Podcast",
        "description": 'About <a href="https://example.com">MIT</a><script>x()</script>',
        "url": "https://example.com/mit-podcast",
        "image_url": "https://example.com/cover.png",
        "topics": "Science, Engineering",
        "offered_by": "MIT Open Learning",
        "rss_url": f"https://{readable_id}",
        "apple_podcasts_url": "https://podcasts.apple.com/mit",
        "google_podcasts_url": None,
        "last_modified": "2026-10-01T06:00:00Z",
        "etl_source": "podcast",
        "platform": "podcast",
        "resource_type": "podcast",
        "availability": "anytime",
        "published": 1,
        **overrides,
    }


def episode_row(readable_id="guid-1", podcast="feeds.example.com/mit/", **overrides):
    """Row of integrations__learn__podcast_episodes"""
    return {
        "readable_id": readable_id,
        "podcast_readable_id": podcast,
        "title": f"Episode {readable_id}",
        "description": "The <i>first</i> episode.",
        "url": f"https://example.com/{readable_id}",
        "audio_url": f"https://example.com/{readable_id}.mp3",
        "episode_link": f"https://example.com/{readable_id}",
        "image_url": None,
        "duration_raw": "72:59",
        "published_on_raw": "Wed, 01 May 2024 12:00:00 +0000",
        "rss": "<item><guid>guid-1</guid></item>",
        "topics": "Science, Engineering",
        "offered_by": "MIT Open Learning",
        "etl_source": "podcast",
        "platform": "podcast",
        "resource_type": "podcast_episode",
        "availability": "anytime",
        "published": 1,
        **overrides,
    }


def test_transform_youtube_video_matches_transform_video():
    """The dict has transform_video's keys, with the description cleaned as it is there"""
    LearningResourceOfferorFactory.create(is_mitx=True)

    assert warehouse_media.transform_youtube_video(video_row(), "mitx") == {
        "readable_id": "vid-1",
        "platform": "youtube",
        "etl_source": "youtube",
        "resource_type": "video",
        "title": "Video vid-1",
        "description": "About <b>the</b> video.",
        "image": {"url": "https://i.ytimg.com/vi/vid-1/hqdefault.jpg"},
        "last_modified": "2024-05-01T12:00:00+00:00",
        "url": "https://www.youtube.com/watch?v=vid-1",
        "offered_by": {"code": "mitx"},
        "published": True,
        "video": {"duration": "PT1H2M3S"},
        "availability": "anytime",
        "youtube_id": "vid-1",
    }


@pytest.mark.parametrize(
    "stored",
    [
        "2024-05-01T12:00:00Z",
        "2024-05-01T12:00:00.000",
        "2024-05-01T08:00:00-04:00",
        datetime(2024, 5, 1, 12, 0),  # noqa: DTZ001
    ],
)
def test_transform_youtube_video_reads_last_modified_as_utc(stored):
    """A warehouse timestamp with no zone is UTC"""
    video = warehouse_media.transform_youtube_video(
        video_row(last_modified=stored), "mitx"
    )
    assert datetime.fromisoformat(video["last_modified"]) == datetime(
        2024, 5, 1, 12, 0, tzinfo=UTC
    )
    assert datetime.fromisoformat(video["last_modified"]).tzinfo is not None


@pytest.mark.parametrize(
    ("offered_by", "expected"), [("not-an-offeror", None), (None, None)]
)
def test_transform_youtube_video_drops_an_unknown_offered_by(offered_by, expected):
    """parse_offered_by returns None for a code outside OfferedBy"""
    video = warehouse_media.transform_youtube_video(video_row(), offered_by)
    assert video["offered_by"] is expected


@pytest.mark.parametrize(("stored", "expected"), [(1, True), (0, False)])
def test_transform_youtube_playlist(stored, expected):
    """The dict has transform_playlist's keys, and create_videos is a bool"""
    playlist = warehouse_media.transform_youtube_playlist(
        playlist_row(create_videos=stored), [video_row("vid-a"), video_row("vid-b")]
    )

    assert set(playlist) == {
        "playlist_id",
        "title",
        "published",
        "platform",
        "etl_source",
        "offered_by",
        "videos",
        "url",
        "image",
        "availability",
        "create_videos",
    }
    assert playlist["playlist_id"] == "PL-one"
    assert playlist["create_videos"] is expected
    assert playlist["image"] == {
        "url": "https://i.ytimg.com/vi/abc/hqdefault.jpg",
        "alt": "Playlist PL-one",
    }
    assert [video["readable_id"] for video in playlist["videos"]] == ["vid-a", "vid-b"]
    assert playlist["videos"][0]["offered_by"] == playlist["offered_by"]


def sync_youtube(*views, **kwargs):
    """Prepare the views and sync the channels, as SyncYouTubeTask does"""
    return warehouse_media.sync_youtube_channels(
        views[0], warehouse_media.prepare_youtube_sync(*views, **kwargs)
    )


def sync_and_load_youtube(*views):
    """
    Run the channel sync and load each playlist it returns, as the task does.
    Returns the (channel id, playlist id) pairs that were loaded.
    """
    with writing_as(Pipeline.WAREHOUSE):
        to_load = sync_youtube(*views)
        # load_playlist pops the keys it reads
        loaded = [(channel_id, data["playlist_id"]) for channel_id, data in to_load]
        for channel_id, playlist_data in to_load:
            warehouse_media.loaders.load_playlist(
                VideoChannel.objects.get(channel_id=channel_id), playlist_data
            )
    return loaded


def test_sync_youtube_loads_playlists_and_videos_in_order(warehouse_owns_youtube):
    """Channels, playlists and videos are created, with the videos in position order"""
    to_load = sync_and_load_youtube(
        [channel_row()],
        [playlist_row("PL-one"), playlist_row("PL-two")],
        [
            membership_row("PL-one", "vid-b", 1),
            membership_row("PL-one", "vid-a", 0),
            membership_row("PL-two", "vid-a", 0),
        ],
        [video_row("vid-a"), video_row("vid-b")],
    )

    assert to_load == [("UC-mitx", "PL-one"), ("UC-mitx", "PL-two")]
    channel = VideoChannel.objects.get(channel_id="UC-mitx")
    assert channel.title == "Channel UC-mitx"
    assert channel.published is True

    playlist = LearningResource.objects.get(
        readable_id="PL-one", resource_type=LearningResourceType.video_playlist.name
    )
    assert playlist.published is True
    assert playlist.video_playlist.channel == channel
    assert list(
        playlist.children.filter(
            relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value
        )
        .order_by("position")
        .values_list("child__readable_id", flat=True)
    ) == ["vid-a", "vid-b"]

    video = LearningResource.objects.get(
        readable_id="vid-a", resource_type=LearningResourceType.video.name
    )
    assert video.description == "About <b>the</b> video."
    assert video.video.duration == "PT1H2M3S"
    assert video.last_modified == datetime(2024, 5, 1, 12, 0, tzinfo=UTC)


def test_sync_youtube_unpublishes_what_the_views_no_longer_list(
    warehouse_owns_youtube,
):
    """A playlist gone from its channel and a channel gone from the view are unpublished"""
    kept_channel = VideoChannelFactory.create(
        channel_id="UC-mitx", etl_source=ETLSource.youtube.name, published=True
    )
    removed_playlist = VideoPlaylistFactory.create(
        channel=kept_channel
    ).learning_resource
    removed_channel = VideoChannelFactory.create(
        etl_source=ETLSource.youtube.name, published=True
    )
    orphaned_playlist = VideoPlaylistFactory.create(
        channel=removed_channel
    ).learning_resource

    sync_and_load_youtube(
        [channel_row()],
        [playlist_row("PL-one")],
        [membership_row("PL-one", "vid-a", 0)],
        [video_row("vid-a")],
    )

    removed_playlist.refresh_from_db()
    orphaned_playlist.refresh_from_db()
    removed_channel.refresh_from_db()
    assert removed_playlist.published is False
    assert orphaned_playlist.published is False
    assert removed_channel.published is False


def test_sync_youtube_keeps_a_channel_with_no_playlists(warehouse_owns_youtube):
    """A channel the view lists stays published when no playlist is under it"""
    to_load = sync_and_load_youtube(
        [channel_row(), channel_row("UC-empty")],
        [playlist_row("PL-one")],
        [membership_row("PL-one", "vid-a", 0)],
        [video_row("vid-a")],
    )

    assert len(to_load) == 1
    assert VideoChannel.objects.get(channel_id="UC-empty").published is True


def shadow_youtube(*views):
    """
    Shadow the warehouse's youtube sync as SyncYouTubeTask does, with the
    warehouse as the shadow of both pairs. Returns the reports by type.
    """
    ETLSourceOwnership.objects.filter(etl_source=ETLSource.youtube.name).update(
        owner=Pipeline.LEGACY, shadow=Pipeline.WAREHOUSE
    )
    with writing_as(Pipeline.WAREHOUSE):
        _, reports = shadow.run_shadow(
            [(ETLSource.youtube.name, warehouse_media.YOUTUBE_TYPES)],
            lambda: shadow.observe_youtube(
                warehouse_media.playlists_to_load(
                    views[0], warehouse_media.prepare_youtube_sync(*views)
                )
            ),
        )
    return {report.resource_type: report for report in reports}


def stored_youtube():
    """Return the youtube resources, playlist videos and channels as stored"""
    return (
        list(LearningResource.objects.order_by("id").values()),
        list(
            LearningResource.objects.filter(
                resource_type=LearningResourceType.video_playlist.name
            )
            .order_by("id")
            .values_list(
                "readable_id", "children__child__readable_id", "children__position"
            )
        ),
        list(VideoChannel.objects.order_by("channel_id").values()),
    )


YOUTUBE_VIEWS = (
    [channel_row()],
    [playlist_row("PL-one"), playlist_row("PL-two")],
    [
        membership_row("PL-one", "vid-a", 0),
        membership_row("PL-one", "vid-b", 1),
        membership_row("PL-two", "vid-a", 0),
    ],
    [video_row("vid-a"), video_row("vid-b")],
)


def test_sync_youtube_as_a_shadow_of_what_it_loaded_is_unchanged(
    warehouse_owns_youtube, mock_search
):
    """A shadow of the views the warehouse just loaded finds nothing to change"""
    sync_and_load_youtube(*YOUTUBE_VIEWS)
    mock_search.upsert.reset_mock()
    before = stored_youtube()

    reports = shadow_youtube(*YOUTUBE_VIEWS)

    assert set(reports) == set(warehouse_media.YOUTUBE_TYPES)
    for report in reports.values():
        assert report.error == ""
        assert report.counts["unchanged"] == report.counts["before"] == 2
        assert report.details["field_counts"] == {}
    assert stored_youtube() == before
    mock_search.upsert.assert_not_called()


def test_sync_youtube_as_a_shadow_reports_playlist_and_video_changes(
    warehouse_owns_youtube, mock_search
):
    """
    A dropped playlist, a video no kept playlist lists, a reorder, a new
    playlist and video and a retitled video are reported, and nothing is written
    """
    sync_and_load_youtube(*YOUTUBE_VIEWS)
    mock_search.upsert.reset_mock()
    mock_search.bulk_deindex.reset_mock()
    before = stored_youtube()

    reports = shadow_youtube(
        [channel_row()],
        [playlist_row("PL-one"), playlist_row("PL-three")],
        [
            membership_row("PL-one", "vid-a", 0),
            membership_row("PL-three", "vid-c", 0),
        ],
        [video_row("vid-a", title="Retitled"), video_row("vid-c")],
    )

    playlists = reports[LearningResourceType.video_playlist.name]
    assert playlists.counts["created"] == 1
    assert playlists.details["created"] == ["PL-three"]
    assert playlists.details["unpublished"] == ["PL-two"]
    assert playlists.details["changed"] == {
        "PL-one": {"videos": [["vid-a", "vid-b"], ["vid-a"]]}
    }
    videos = reports[LearningResourceType.video.name]
    assert videos.details["created"] == ["vid-c"]
    assert videos.details["unpublished"] == ["vid-b"]
    assert videos.details["changed"] == {
        "vid-a": {"title": ["Video vid-a", "Retitled"]}
    }
    assert stored_youtube() == before
    mock_search.upsert.assert_not_called()
    mock_search.bulk_deindex.assert_not_called()


def test_sync_youtube_as_a_shadow_lists_a_repeated_video_once(
    warehouse_owns_youtube,
):
    """
    load_playlist relates a video a playlist lists twice once, at its first
    position, so the shadow of that playlist finds nothing to change
    """
    views = (
        [channel_row()],
        [playlist_row("PL-one")],
        [
            membership_row("PL-one", "vid-a", 0),
            membership_row("PL-one", "vid-b", 1),
            membership_row("PL-one", "vid-a", 2),
        ],
        [video_row("vid-a"), video_row("vid-b")],
    )
    sync_and_load_youtube(*views)
    assert list(
        LearningResource.objects.get(readable_id="PL-one")
        .children.order_by("position")
        .values_list("child__readable_id", flat=True)
    ) == ["vid-a", "vid-b"]

    reports = shadow_youtube(*views)

    for report in reports.values():
        assert report.details["changed"] == {}
        assert report.counts["unchanged"] == report.counts["before"]


@pytest.mark.parametrize(
    "hidden",
    [{"published": False}, {"release_date": datetime(2999, 1, 1, tzinfo=UTC)}],
)
def test_sync_youtube_as_a_shadow_compares_content_file_playlists(
    warehouse_owns_youtube, hidden
):
    """
    A create_videos=False playlist's videos are compared as the content files
    make them, and one with too few matches left is reported unpublished. A
    content file that is unpublished or not yet released does not match.
    """
    run = LearningResourceRunFactory.create(published=True)
    content_files = {
        video_id: ContentFileFactory.create(youtube_id=video_id, run=run)
        for video_id in ("vid-a", "vid-b", "vid-c")
    }
    views = (
        [channel_row()],
        [
            playlist_row("PL-ocw", create_videos=0),
            playlist_row("PL-gone", create_videos=0),
        ],
        [
            membership_row("PL-ocw", "vid-a", 0),
            membership_row("PL-ocw", "vid-b", 1),
            membership_row("PL-gone", "vid-c", 0),
        ],
        [video_row("vid-a"), video_row("vid-b"), video_row("vid-c")],
    )
    sync_and_load_youtube(*views)
    assert (
        LearningResource.objects.get(readable_id="vid-a").title
        == content_files["vid-a"].title
    )
    ContentFile.objects.filter(id=content_files["vid-c"].id).update(**hidden)
    before = stored_youtube()

    reports = shadow_youtube(*views)

    playlists = reports[LearningResourceType.video_playlist.name]
    assert playlists.details["unpublished"] == ["PL-gone"]
    assert playlists.counts["unchanged"] == 1
    videos = reports[LearningResourceType.video.name]
    assert videos.details["unpublished"] == ["vid-c"]
    assert videos.counts["unchanged"] == 2
    for report in reports.values():
        assert report.error == ""
        assert report.details["field_counts"] == {}
    assert stored_youtube() == before


def test_sync_youtube_as_a_shadow_reads_content_files_without_their_content(
    warehouse_owns_youtube,
):
    """
    A shadow reads the content files of every OCW playlist at once, so it must
    leave out their content (transcripts) and the course's descriptions, and
    load nothing it skipped one file at a time.
    """
    run = LearningResourceRunFactory.create(published=True)
    for video_id in ("vid-a", "vid-b"):
        ContentFileFactory.create(youtube_id=video_id, run=run, content="x" * 10_000)
    views = (
        [channel_row()],
        [playlist_row("PL-ocw", create_videos=0)],
        [membership_row("PL-ocw", "vid-a", 0), membership_row("PL-ocw", "vid-b", 1)],
        [video_row("vid-a"), video_row("vid-b")],
    )
    sync_and_load_youtube(*views)

    with CaptureQueriesContext(connection) as context:
        reports = shadow_youtube(*views)

    content_file_queries = [
        query["sql"]
        for query in context.captured_queries
        if 'FROM "learning_resources_contentfile"' in query["sql"]
    ]
    # _kept_playlists' youtube ids, then _matched_content_files
    assert len(content_file_queries) == 2
    for sql in content_file_queries:
        assert '"learning_resources_contentfile"."content"' not in sql
        assert '"learning_resources_contentfile"."summary"' not in sql
        assert '"learning_resources_learningresource"."full_description"' not in sql
    for report in reports.values():
        assert report.error == ""
        assert report.details["field_counts"] == {}


def test_sync_youtube_as_a_shadow_finds_a_content_file_video_on_another_platform(
    warehouse_owns_youtube,
):
    """
    load_video_with_content_file finds a video by its etl_source and not its
    platform, and moves it to its course's platform, so a youtube video that
    an OCW content file now matches is reported updated, not created and
    unpublished
    """
    youtube_views = (
        [channel_row()],
        [playlist_row("PL-one")],
        [membership_row("PL-one", "vid-a", 0)],
        [video_row("vid-a")],
    )
    sync_and_load_youtube(*youtube_views)
    video_id = LearningResource.objects.get(readable_id="vid-a").id
    run = LearningResourceRunFactory.create(
        published=True,
        learning_resource__platform=LearningResourcePlatformFactory.create(
            code=PlatformType.ocw.name
        ),
    )
    ContentFileFactory.create(youtube_id="vid-a", run=run)
    ocw_views = (
        youtube_views[0],
        [playlist_row("PL-one", create_videos=0)],
        *youtube_views[2:],
    )

    reports = shadow_youtube(*ocw_views)

    videos = reports[LearningResourceType.video.name]
    assert videos.details["created"] == []
    assert videos.details["unpublished"] == []
    assert videos.details["changed"]["vid-a"]["platform"] == [
        PlatformType.youtube.name,
        PlatformType.ocw.name,
    ]
    # and the owner's load does what the report says
    ETLSourceOwnership.objects.filter(etl_source=ETLSource.youtube.name).update(
        owner=Pipeline.WAREHOUSE
    )
    sync_and_load_youtube(*ocw_views)
    video = LearningResource.objects.get(readable_id="vid-a")
    assert video.id == video_id
    assert video.platform.code == PlatformType.ocw.name


def test_sync_youtube_as_a_shadow_compares_content_file_topics_as_they_are(
    warehouse_owns_youtube,
):
    """
    load_video_with_content_file copies its course's topics without adding
    their parents, so a parent the course lacks is not reported as a change
    """
    science = LearningResourceTopicFactory.create(name="Science", parent=None)
    physics = LearningResourceTopicFactory.create(name="Physics", parent=science)
    optics = LearningResourceTopicFactory.create(name="Optics", parent=science)
    run = LearningResourceRunFactory.create(
        published=True, learning_resource__topics=[physics]
    )
    ContentFileFactory.create(youtube_id="vid-a", run=run)
    views = (
        [channel_row()],
        [playlist_row("PL-ocw", create_videos=0)],
        [membership_row("PL-ocw", "vid-a", 0)],
        [video_row("vid-a")],
    )
    sync_and_load_youtube(*views)
    video = LearningResource.objects.get(readable_id="vid-a")
    assert list(video.topics.values_list("name", flat=True)) == ["Physics"]

    unchanged = shadow_youtube(*views)
    run.learning_resource.topics.add(optics)
    changed = shadow_youtube(*views)

    assert unchanged[LearningResourceType.video.name].details["changed"] == {}
    assert changed[LearningResourceType.video.name].details["changed"] == {
        "vid-a": {"topics": [["Physics"], ["Optics", "Physics"]]}
    }


def test_sync_youtube_as_a_shadow_compares_content_file_licenses(
    warehouse_owns_youtube,
):
    """load_video_with_content_file copies its content file's license to the video"""
    run = LearningResourceRunFactory.create(published=True)
    content_file = ContentFileFactory.create(
        youtube_id="vid-a", run=run, license=OCW_DEFAULT_LICENSE
    )
    views = (
        [channel_row()],
        [playlist_row("PL-ocw", create_videos=0)],
        [membership_row("PL-ocw", "vid-a", 0)],
        [video_row("vid-a")],
    )
    sync_and_load_youtube(*views)
    by_nc = f"{CC_LICENSES_URL}by-nc/4.0/"

    unchanged = shadow_youtube(*views)
    ContentFile.objects.filter(id=content_file.id).update(license=by_nc)
    changed = shadow_youtube(*views)

    assert unchanged[LearningResourceType.video.name].details["changed"] == {}
    assert changed[LearningResourceType.video.name].details["changed"] == {
        "vid-a": {"video.license": [OCW_DEFAULT_LICENSE, by_nc]}
    }


def test_sync_youtube_does_nothing_unless_the_warehouse_owns_youtube():
    """With no ownership row the legacy ETL owns youtube, and nothing is prepared"""
    with writing_as(Pipeline.WAREHOUSE):
        prepared = warehouse_media.prepare_youtube_sync(
            [channel_row()],
            [playlist_row()],
            [membership_row("PL-one", "vid-a", 0)],
            [video_row("vid-a")],
        )

    assert prepared is None
    assert not VideoChannel.objects.exists()
    assert not LearningResource.objects.exists()


@pytest.mark.parametrize(
    "empty", ["channels", "playlists", "playlist_videos", "videos"]
)
def test_sync_youtube_refuses_an_empty_view(warehouse_owns_youtube, empty):
    """An empty view would unpublish what it no longer lists, so nothing is loaded"""
    existing = VideoPlaylistFactory.create(
        channel=VideoChannelFactory.create(
            channel_id="UC-mitx", etl_source=ETLSource.youtube.name
        )
    ).learning_resource
    views = {
        "channels": [channel_row()],
        "playlists": [playlist_row()],
        "playlist_videos": [membership_row("PL-one", "vid-a", 0)],
        "videos": [video_row("vid-a")],
    }
    views[empty] = []

    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(ExtractException, match=f"no rows in {empty}"),
    ):
        warehouse_media.prepare_youtube_sync(**views)

    existing.refresh_from_db()
    assert existing.published is True


@pytest.mark.parametrize(
    ("playlists", "memberships", "message"),
    [
        (
            [playlist_row()],
            [membership_row("PL-one", "vid-gone", 0)],
            "PL-one lists video vid-gone",
        ),
        (
            [playlist_row(create_videos=None)],
            [membership_row("PL-one", "vid-a", 0)],
            "PL-one has no create_videos value",
        ),
    ],
)
def test_sync_youtube_writes_nothing_when_a_row_is_bad(
    warehouse_owns_youtube, playlists, memberships, message
):
    """A view out of step with another, or a missing flag, fails before any write"""
    existing = VideoPlaylistFactory.create(
        channel=VideoChannelFactory.create(etl_source=ETLSource.youtube.name)
    ).learning_resource

    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(ExtractException, match=message),
    ):
        warehouse_media.prepare_youtube_sync(
            [channel_row()], playlists, memberships, [video_row("vid-a")]
        )

    existing.refresh_from_db()
    assert existing.published is True
    assert not VideoChannel.objects.filter(channel_id="UC-mitx").exists()


def test_transform_podcast_matches_the_podcast_etl():
    """The dicts have podcast.transform's keys, cleaned and parsed as it does"""
    podcast = warehouse_media.transform_podcast(
        podcast_row(),
        [
            episode_row(),
            episode_row(
                "guid-2",
                image_url="https://example.com/ep2.png",
                duration_raw=None,
                published_on_raw="not a date",
                rss=None,
                description=None,
            ),
        ],
    )
    first, second = podcast.pop("episodes")

    assert podcast == {
        "readable_id": "feeds.example.com/mit/",
        "title": "MIT Podcast",
        "etl_source": "podcast",
        "resource_type": "podcast",
        "offered_by": {"name": "MIT Open Learning"},
        "description": 'About <a href="https://example.com" rel="noopener noreferrer">MIT</a>',
        "image": {"url": "https://example.com/cover.png"},
        "published": True,
        "url": "https://example.com/mit-podcast",
        "topics": [{"name": "Science"}, {"name": "Engineering"}],
        "podcast": {
            "apple_podcasts_url": "https://podcasts.apple.com/mit",
            "google_podcasts_url": None,
            "rss_url": "https://feeds.example.com/mit/",
        },
        "availability": "anytime",
    }
    assert first == {
        "readable_id": "guid-1",
        "etl_source": "podcast",
        "resource_type": "podcast_episode",
        "title": "Episode guid-1",
        "offered_by": {"name": "MIT Open Learning"},
        "description": "The <i>first</i> episode.",
        "url": "https://example.com/guid-1",
        "image": {"url": "https://example.com/cover.png"},
        "last_modified": datetime(2024, 5, 1, 12, 0, tzinfo=UTC),
        "published": True,
        "topics": [{"name": "Science"}, {"name": "Engineering"}],
        "podcast_episode": {
            "audio_url": "https://example.com/guid-1.mp3",
            "episode_link": "https://example.com/guid-1",
            "duration": "PT1H12M59S",
            "rss": "<item><guid>guid-1</guid></item>",
        },
        "availability": "anytime",
    }
    assert second["image"] == {"url": "https://example.com/ep2.png"}
    assert second["description"] is None
    assert second["last_modified"] is None
    assert second["podcast_episode"] == {
        "audio_url": "https://example.com/guid-2.mp3",
        "episode_link": "https://example.com/guid-2",
        "duration": None,
    }


def test_sync_podcasts_loads_and_unpublishes(warehouse_owns_podcasts):
    """Podcasts and episodes are created, and one gone from the view is unpublished"""
    LearningResourceOfferorFactory.create(name="MIT Open Learning")
    with writing_as(Pipeline.WAREHOUSE):
        warehouse_media.sync_podcasts(
            [podcast_row(), podcast_row("feeds.example.com/gone/")],
            [
                episode_row("guid-1"),
                episode_row("guid-2"),
                episode_row("guid-3", podcast="feeds.example.com/gone/"),
            ],
        )
        loaded = warehouse_media.sync_podcasts(
            [podcast_row()], [episode_row("guid-1")], allow_mass_unpublish=True
        )

    assert loaded == 1
    podcast = LearningResource.objects.get(
        readable_id="feeds.example.com/mit/",
        resource_type=LearningResourceType.podcast.name,
    )
    assert podcast.published is True
    assert podcast.offered_by.name == "MIT Open Learning"
    published = dict(
        LearningResource.objects.filter(
            resource_type=LearningResourceType.podcast_episode.name
        ).values_list("readable_id", "published")
    )
    assert published == {"guid-1": True, "guid-2": False, "guid-3": False}
    assert (
        LearningResource.objects.get(readable_id="feeds.example.com/gone/").published
        is False
    )
    episode = LearningResource.objects.get(readable_id="guid-1")
    assert episode.podcast_episode.duration == "PT1H12M59S"
    assert episode.podcast_episode.rss == "<item><guid>guid-1</guid></item>"


def test_sync_podcasts_as_a_shadow_compares_without_writing(warehouse_owns_podcasts):
    """A shadow of the warehouse reaches the loaders' comparison and writes nothing"""
    LearningResourceOfferorFactory.create(name="MIT Open Learning")
    podcasts = [podcast_row()]
    episodes = [episode_row("guid-1"), episode_row("guid-2")]
    with writing_as(Pipeline.WAREHOUSE):
        warehouse_media.sync_podcasts(podcasts, episodes)
    ETLSourceOwnership.objects.filter(etl_source=ETLSource.podcast.name).update(
        owner=Pipeline.LEGACY, shadow=Pipeline.WAREHOUSE
    )
    before = list(LearningResource.objects.order_by("id").values())

    with writing_as(Pipeline.WAREHOUSE):
        _, reports = shadow.run_shadow(
            [(ETLSource.podcast.name, warehouse_media.PODCAST_TYPES)],
            lambda: warehouse_media.sync_podcasts(podcasts, episodes),
        )

    assert len(reports) == len(warehouse_media.PODCAST_TYPES)
    for report in reports:
        assert report.error == ""
        assert report.counts["unchanged"] == report.counts["before"] > 0
    assert list(LearningResource.objects.order_by("id").values()) == before


def test_sync_podcasts_does_nothing_unless_the_warehouse_owns_podcasts():
    """With no ownership row the legacy ETL owns podcasts, and nothing is written"""
    with writing_as(Pipeline.WAREHOUSE):
        loaded = warehouse_media.sync_podcasts([podcast_row()], [episode_row()])

    assert loaded == 0
    assert not LearningResource.objects.exists()


@pytest.mark.parametrize("empty", ["podcasts", "episodes"])
def test_sync_podcasts_refuses_an_empty_view(warehouse_owns_podcasts, empty):
    """An empty episodes view would unpublish every podcast, so nothing is loaded"""
    views = {"podcasts": [podcast_row()], "episodes": [episode_row()]}
    with writing_as(Pipeline.WAREHOUSE):
        warehouse_media.sync_podcasts(**views)
    views[empty] = []

    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(ExtractException, match=f"no rows in {empty}"),
    ):
        warehouse_media.sync_podcasts(**views)

    assert LearningResource.objects.filter(published=True).count() == 2


@pytest.mark.parametrize(
    "unloadable",
    [{"title": None}, {"published_on_raw": None}, {"published_on_raw": "not a date"}],
)
def test_sync_podcasts_skips_a_podcast_with_an_unloadable_episode(
    warehouse_owns_podcasts, unloadable
):
    """
    An episode without a title or a pubDate skips its podcast, which keeps what
    it had, and the others are loaded
    """
    views = (
        [podcast_row(), podcast_row("feeds.example.com/other/")],
        [
            episode_row("guid-1"),
            episode_row("guid-2", podcast="feeds.example.com/other/"),
        ],
    )
    with writing_as(Pipeline.WAREHOUSE):
        assert warehouse_media.sync_podcasts(*views) == 2
        stored = LearningResource.objects.get(readable_id="guid-1").last_modified
        views[1][0] = episode_row("guid-1", **unloadable)
        assert warehouse_media.sync_podcasts(*views) == 1

    episode = LearningResource.objects.get(readable_id="guid-1")
    assert episode.last_modified == stored
    assert episode.title == "Episode guid-1"
    assert (
        LearningResource.objects.filter(
            readable_id__in=["feeds.example.com/mit/", "guid-1", "guid-2"],
            published=True,
        ).count()
        == 3
    )


def test_sync_podcasts_refuses_to_unpublish_more_than_the_limit(
    warehouse_owns_podcasts,
):
    """A view missing over a tenth of the published episodes is a short read"""
    podcasts = [podcast_row()]
    episodes = [episode_row(f"guid-{number}") for number in range(20)]
    with writing_as(Pipeline.WAREHOUSE):
        warehouse_media.sync_podcasts(podcasts, episodes)
        # two of twenty is at the limit, three is over it
        assert warehouse_media.sync_podcasts(podcasts, episodes[:18]) == 1
        with pytest.raises(
            ExtractException, match="3 of 18 published podcast podcast_episode"
        ):
            warehouse_media.sync_podcasts(podcasts, episodes[:15])

    assert (
        LearningResource.objects.filter(
            resource_type=LearningResourceType.podcast_episode.name, published=True
        ).count()
        == 18
    )


def test_sync_youtube_refuses_to_unpublish_more_than_the_limit(
    warehouse_owns_youtube,
):
    """A videos view missing over a tenth of the published videos writes nothing"""
    videos = [video_row(f"vid-{number}") for number in range(10)]
    views = [
        [channel_row()],
        [playlist_row("PL-one"), playlist_row("PL-two")],
        [membership_row("PL-one", f"vid-{number}", number) for number in range(10)]
        + [membership_row("PL-two", "vid-0", 0)],
        videos,
    ]
    sync_and_load_youtube(*views)

    short = [views[0], views[1], views[2][:8] + views[2][10:], videos[:8]]
    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(ExtractException, match="2 of 10 published youtube video "),
    ):
        warehouse_media.prepare_youtube_sync(*short)
    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(
            ExtractException, match="1 of 2 published youtube video_playlist"
        ),
    ):
        warehouse_media.prepare_youtube_sync(
            views[0], views[1][:1], views[2][:10], videos
        )

    assert LearningResource.objects.filter(published=True).count() == 12
    with writing_as(Pipeline.WAREHOUSE):
        to_load = sync_youtube(*short, allow_mass_unpublish=True)
    assert len(to_load) == 2


@pytest.mark.parametrize(
    "unmatched",
    [{"published": False}, {"run__published": False}],
)
def test_sync_youtube_counts_a_playlist_load_playlist_would_unpublish(
    warehouse_owns_youtube, unmatched
):
    """
    A listed create_videos=False playlist short of matches with published
    content files on published runs is not kept
    """
    channel = VideoChannelFactory.create(channel_id="UC-mitx")
    for playlist_id in ("PL-one", "PL-two"):
        VideoPlaylistFactory.create(
            channel=channel,
            learning_resource__readable_id=playlist_id,
            learning_resource__etl_source=ETLSource.youtube.name,
            learning_resource__published=True,
        )
    video_ids = [f"vid-{number}" for number in range(5)]
    views = [
        [channel_row()],
        [playlist_row("PL-one"), playlist_row("PL-two", create_videos=0)],
        [
            membership_row(playlist, video_id, position)
            for playlist in ("PL-one", "PL-two")
            for position, video_id in enumerate(video_ids)
        ],
        [video_row(video_id) for video_id in video_ids],
    ]

    # two of five matched is under OCW_PLAYLIST_VIDEO_THRESHOLD, and a removed
    # content file or run does not match
    ContentFileFactory.create(youtube_id="vid-0")
    ContentFileFactory.create(youtube_id="vid-1")
    if "run__published" in unmatched:
        ContentFileFactory.create(
            youtube_id="vid-2", run=LearningResourceRunFactory.create(published=False)
        )
    else:
        ContentFileFactory.create(youtube_id="vid-2", **unmatched)
    with (
        writing_as(Pipeline.WAREHOUSE),
        pytest.raises(
            ExtractException, match="1 of 2 published youtube video_playlist"
        ),
    ):
        warehouse_media.prepare_youtube_sync(*views)
    assert (
        LearningResource.objects.filter(
            resource_type=LearningResourceType.video_playlist.name, published=True
        ).count()
        == 2
    )

    ContentFileFactory.create(youtube_id="vid-2")
    with writing_as(Pipeline.WAREHOUSE):
        assert len(sync_youtube(*views)) == 2


def test_sync_podcasts_counts_a_podcast_without_episodes_as_unpublished(
    warehouse_owns_podcasts,
):
    """A listed podcast with no episode rows is not kept, whatever the episode share"""
    small_feeds = [f"feeds.example.com/small-{number}/" for number in range(2)]
    podcasts = [podcast_row(), *(podcast_row(feed) for feed in small_feeds)]
    episodes = [episode_row(f"guid-{number}") for number in range(30)] + [
        episode_row(f"small-{number}", podcast=feed)
        for number, feed in enumerate(small_feeds)
    ]
    with writing_as(Pipeline.WAREHOUSE):
        warehouse_media.sync_podcasts(podcasts, episodes)
        # 2 of 32 episodes is under the limit, 2 of 3 podcasts is not
        with pytest.raises(ExtractException, match="2 of 3 published podcast podcast "):
            warehouse_media.sync_podcasts(podcasts, episodes[:30])

    assert (
        LearningResource.objects.filter(
            resource_type=LearningResourceType.podcast.name, published=True
        ).count()
        == 3
    )
