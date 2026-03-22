"""Tests for the Navigator URL extraction."""

import pytest
from sf_releasenote.scraper.navigator import (
    _extract_article_id,
    _is_release_note_link,
    _make_article_url,
)


class TestHelpers:
    def test_extract_article_id_from_query(self):
        url = "https://help.salesforce.com/s/articleView?id=release-notes.rn_apex.htm&type=5"
        assert _extract_article_id(url) == "release-notes.rn_apex.htm"

    def test_extract_article_id_none_on_missing(self):
        assert _extract_article_id("https://example.com") is None

    def test_is_release_note_link_true(self):
        assert _is_release_note_link("?id=release-notes.rn_apex.htm")

    def test_is_release_note_link_excludes_index(self):
        assert not _is_release_note_link(
            "?id=release-notes.salesforce_release_notes.htm"
        )

    def test_make_article_url_japanese(self):
        url = _make_article_url("release-notes.rn_apex.htm", "ja")
        assert "language=ja" in url
        assert "release-notes.rn_apex.htm" in url

    def test_make_article_url_english(self):
        url = _make_article_url("release-notes.rn_apex.htm", "en_US")
        assert "language=en_US" in url
