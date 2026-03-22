"""Shared pytest fixtures."""

import pytest
from datetime import datetime
from sf_releasenote.models import ReleaseNote, ScrapingResult


@pytest.fixture
def sample_note() -> ReleaseNote:
    return ReleaseNote(
        version="Spring '26",
        category="Apex",
        subcategory="Apex Language",
        feature_name="Apex Cursors (Generally Available)",
        description="Apex cursors let you work with large SOQL result sets in manageable chunks.",
        impact="Available to all users",
        editions="Enterprise, Unlimited, Developer",
        url="https://help.salesforce.com/s/articleView?id=release-notes.rn_apex_cursors.htm",
    )


@pytest.fixture
def sample_result(sample_note) -> ScrapingResult:
    result = ScrapingResult(
        version="Spring '26",
        fetched_at=datetime(2026, 3, 21, 12, 0, 0),
    )
    result.add_note(sample_note)
    result.add_note(
        ReleaseNote(
            version="Spring '26",
            category="Lightning Web Components",
            subcategory="Dynamic Events",
            feature_name="Dynamic Event Listeners",
            description="LWC now supports dynamic event listeners.",
            impact="Developers",
            editions="All",
            url="https://help.salesforce.com/s/articleView?id=release-notes.rn_lwc_events.htm",
        )
    )
    return result
