"""Tests for data models."""

import pytest
from datetime import datetime
from sf_releasenote.models import ReleaseNote, ScrapingResult


def test_release_note_frozen():
    note = ReleaseNote(
        version="Spring '26",
        category="Apex",
        subcategory="",
        feature_name="Test Feature",
        description="desc",
        impact="all",
        editions="Enterprise",
        url="https://example.com",
    )
    with pytest.raises(Exception):
        object.__setattr__(note, "category", "LWC")  # frozen dataclass raises


def test_scraping_result_total_count(sample_result):
    assert sample_result.total_count == 2


def test_scraping_result_add_error():
    result = ScrapingResult(version="Spring '26")
    result.add_error("Test error", "https://example.com/fail")
    assert result.error_count == 1
    assert "https://example.com/fail" in result.skipped_urls


def test_scraping_result_summary_contains_version(sample_result):
    summary = sample_result.summary()
    assert "Spring '26" in summary
    assert "2" in summary  # total count


def test_release_note_immutability(sample_note):
    """ReleaseNote must be frozen (immutable)."""
    with pytest.raises((AttributeError, TypeError)):
        sample_note.category = "Changed"  # type: ignore[misc]
