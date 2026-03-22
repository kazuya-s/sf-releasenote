"""Tests for scraper_runner.py – parallel worker architecture."""

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sf_releasenote.models import ReleaseNote, ScrapingResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_note(category="Apex", subcategory="Lang", idx=0) -> ReleaseNote:
    return ReleaseNote(
        version="Spring '26",
        category=category,
        subcategory=subcategory,
        feature_name=f"Feature {idx}",
        description="desc",
        impact="all",
        editions="Enterprise",
        url=f"https://example.com/{idx}",
    )


def _make_mock_page() -> AsyncMock:
    page = AsyncMock()
    page.goto = AsyncMock()
    page.wait_for_selector = AsyncMock()
    page.route = AsyncMock()
    page.close = AsyncMock()
    page.content = AsyncMock(return_value="<html></html>")
    return page


def _make_playwright_client_patch(mock_client):
    """
    Build a PlaywrightClient class mock whose instances expose a working
    `managed()` async context manager that yields *mock_client*.
    """
    @asynccontextmanager
    async def _managed():
        yield mock_client

    mock_instance = MagicMock()
    mock_instance.managed = MagicMock(return_value=_managed())

    mock_class = MagicMock(return_value=mock_instance)
    return mock_class


# ---------------------------------------------------------------------------
# _fetch_with_retry
# ---------------------------------------------------------------------------

class TestFetchWithRetry:
    @pytest.mark.asyncio
    async def test_returns_html_on_first_success(self):
        from sf_releasenote.scraper_runner import _fetch_with_retry

        client = MagicMock()
        client.fetch_html = AsyncMock(return_value="<html>ok</html>")
        page = AsyncMock()

        result = await _fetch_with_retry(client, page, "https://example.com")
        assert result == "<html>ok</html>"
        assert client.fetch_html.await_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure_then_succeeds(self):
        from sf_releasenote.scraper_runner import _fetch_with_retry

        client = MagicMock()
        client.fetch_html = AsyncMock(
            side_effect=[Exception("timeout"), "<html>retry ok</html>"]
        )
        page = AsyncMock()

        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            result = await _fetch_with_retry(
                client, page, "https://example.com", max_retries=3
            )

        assert result == "<html>retry ok</html>"
        assert client.fetch_html.await_count == 2
        mock_sleep.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_raises_after_max_retries_exhausted(self):
        from sf_releasenote.scraper_runner import _fetch_with_retry

        client = MagicMock()
        client.fetch_html = AsyncMock(side_effect=Exception("always fails"))
        page = AsyncMock()

        with patch("asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(Exception, match="always fails"):
                await _fetch_with_retry(
                    client, page, "https://example.com", max_retries=3
                )

        assert client.fetch_html.await_count == 3

    @pytest.mark.asyncio
    async def test_exponential_backoff_waits(self):
        """Retry waits must follow 2^attempt: 2s, 4s, 8s."""
        from sf_releasenote.scraper_runner import _fetch_with_retry

        client = MagicMock()
        client.fetch_html = AsyncMock(
            side_effect=[Exception("e1"), Exception("e2"), "<html>ok</html>"]
        )
        page = AsyncMock()
        sleep_calls = []

        async def fake_sleep(secs):
            sleep_calls.append(secs)

        with patch("asyncio.sleep", side_effect=fake_sleep):
            await _fetch_with_retry(
                client, page, "https://example.com", max_retries=3
            )

        # Attempt 1 fails → sleep(2^1=2), attempt 2 fails → sleep(2^2=4)
        assert sleep_calls == [2, 4]


# ---------------------------------------------------------------------------
# run_scraper signature
# ---------------------------------------------------------------------------

class TestRunScraperSignature:
    def test_run_scraper_accepts_concurrency_param(self):
        """run_scraper must accept a concurrency keyword argument."""
        import inspect
        from sf_releasenote.scraper_runner import run_scraper

        sig = inspect.signature(run_scraper)
        assert "concurrency" in sig.parameters

    def test_run_scraper_concurrency_default_matches_config(self):
        import inspect
        from sf_releasenote import config
        from sf_releasenote.scraper_runner import run_scraper

        sig = inspect.signature(run_scraper)
        default = sig.parameters["concurrency"].default
        assert default == config.CONCURRENCY


# ---------------------------------------------------------------------------
# run_scraper integration (mocked browser)
# ---------------------------------------------------------------------------

class TestRunScraperParallel:
    @pytest.mark.asyncio
    async def test_run_scraper_returns_scraping_result(self):
        """Even with mocked browser, run_scraper should return ScrapingResult."""
        from sf_releasenote.scraper_runner import run_scraper

        article_urls = [
            ("Apex", "Lang", "https://example.com/1"),
            ("LWC", "Events", "https://example.com/2"),
        ]

        mock_note = _make_note()
        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value=mock_note)

        mock_page = _make_mock_page()
        mock_client = MagicMock()
        mock_client.fetch_html = AsyncMock(return_value="<html></html>")
        mock_client.create_pages = AsyncMock(return_value=[mock_page, mock_page])

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(return_value=article_urls)

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
            patch(
                "sf_releasenote.scraper_runner.ArticleParser",
                return_value=mock_parser,
            ),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            result = await run_scraper(
                language="ja",
                max_pages=2,
                concurrency=2,
            )

        assert isinstance(result, ScrapingResult)

    @pytest.mark.asyncio
    async def test_run_scraper_handles_empty_article_list(self):
        """If no URLs are collected, result should contain an error."""
        from sf_releasenote.scraper_runner import run_scraper

        mock_client = MagicMock()
        mock_client.create_pages = AsyncMock(return_value=[])

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(return_value=[])

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
        ):
            result = await run_scraper(language="ja", concurrency=2)

        assert result.error_count >= 1

    @pytest.mark.asyncio
    async def test_run_scraper_handles_toc_collection_failure(self):
        """If navigator raises, result should contain an error."""
        from sf_releasenote.scraper_runner import run_scraper

        mock_client = MagicMock()

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(
            side_effect=Exception("TOC failed")
        )

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
        ):
            result = await run_scraper(language="ja", concurrency=2)

        assert result.error_count >= 1

    @pytest.mark.asyncio
    async def test_run_scraper_toc_order_is_preserved(self):
        """Notes must be stored in TOC order regardless of completion order."""
        from sf_releasenote.scraper_runner import run_scraper

        article_urls = [
            ("Cat A", "Sub", "https://example.com/0"),
            ("Cat B", "Sub", "https://example.com/1"),
            ("Cat C", "Sub", "https://example.com/2"),
        ]

        notes = [
            _make_note("Cat A", "Sub", 0),
            _make_note("Cat B", "Sub", 1),
            _make_note("Cat C", "Sub", 2),
        ]

        def parse_side_effect(html, url, category, subcategory, version=None):
            idx = int(url.split("/")[-1])
            return notes[idx]

        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(side_effect=parse_side_effect)

        mock_pages = [_make_mock_page() for _ in range(3)]
        mock_client = MagicMock()
        mock_client.fetch_html = AsyncMock(return_value="<html></html>")
        mock_client.create_pages = AsyncMock(return_value=mock_pages)

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(return_value=article_urls)

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
            patch(
                "sf_releasenote.scraper_runner.ArticleParser",
                return_value=mock_parser,
            ),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            result = await run_scraper(
                language="ja",
                max_pages=3,
                concurrency=3,
            )

        categories = [note.category for note in result.notes]
        assert categories == ["Cat A", "Cat B", "Cat C"]

    @pytest.mark.asyncio
    async def test_run_scraper_fetch_error_recorded_not_raised(self):
        """If fetch_html raises, error is recorded and scraping continues."""
        from sf_releasenote.scraper_runner import run_scraper

        article_urls = [
            ("Apex", "Lang", "https://example.com/ok"),
            ("LWC", "Events", "https://example.com/fail"),
        ]

        mock_note = _make_note()
        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value=mock_note)

        async def fetch_html_side_effect(page, url):
            if "fail" in url:
                raise Exception("Connection error")
            return "<html></html>"

        mock_pages = [_make_mock_page(), _make_mock_page()]
        mock_client = MagicMock()
        mock_client.fetch_html = AsyncMock(side_effect=fetch_html_side_effect)
        mock_client.create_pages = AsyncMock(return_value=mock_pages)

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(return_value=article_urls)

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
            patch(
                "sf_releasenote.scraper_runner.ArticleParser",
                return_value=mock_parser,
            ),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            result = await run_scraper(
                language="ja",
                max_pages=2,
                concurrency=2,
            )

        assert result.error_count >= 1


# ---------------------------------------------------------------------------
# run_scraper – max_pages limiting
# ---------------------------------------------------------------------------

class TestRunScraperMaxPages:
    @pytest.mark.asyncio
    async def test_max_pages_limits_urls(self):
        """When max_pages=1 only one page should be fetched."""
        from sf_releasenote.scraper_runner import run_scraper

        article_urls = [
            ("Apex", "Lang", "https://example.com/1"),
            ("LWC", "Events", "https://example.com/2"),
            ("Flow", "Builder", "https://example.com/3"),
        ]

        mock_note = _make_note()
        mock_parser = MagicMock()
        mock_parser.parse = MagicMock(return_value=mock_note)

        mock_page = _make_mock_page()
        mock_client = MagicMock()
        mock_client.fetch_html = AsyncMock(return_value="<html></html>")
        mock_client.create_pages = AsyncMock(return_value=[mock_page])

        mock_navigator = AsyncMock()
        mock_navigator.collect_article_urls = AsyncMock(return_value=article_urls)

        with (
            patch(
                "sf_releasenote.scraper_runner.PlaywrightClient",
                _make_playwright_client_patch(mock_client),
            ),
            patch(
                "sf_releasenote.scraper_runner.Navigator",
                return_value=mock_navigator,
            ),
            patch(
                "sf_releasenote.scraper_runner.ArticleParser",
                return_value=mock_parser,
            ),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            result = await run_scraper(
                language="ja",
                max_pages=1,
                concurrency=1,
            )

        assert mock_client.fetch_html.await_count == 1
