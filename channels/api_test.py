"""Tests for channel cache invalidation"""

from channels import api


def test_clear_featured_caches(mocker):
    """Clears the featured_resources prefix and purges the channel pages and the
    homepage
    """
    mock_clear = mocker.patch("channels.api.clear_views_caches_and_purge_pages")

    api.clear_featured_caches(
        ["https://learn.example/c/unit/mitx", "https://learn.example/c/topic/math"]
    )

    mock_clear.assert_called_once_with(
        ["featured_resources"],
        [
            "https://learn.example/c/unit/mitx",
            "https://learn.example/c/topic/math",
            "/",
        ],
    )
