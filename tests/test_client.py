"""Tests for PlaywrightClient new methods: fetch_html, create_pages, resource blocking."""

from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
import pytest_asyncio

from sf_releasenote.scraper.client import BLOCKED_RESOURCES, PlaywrightClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_mock_page(html: str = "<html></html>") -> AsyncMock:
    """Return a mock Playwright Page."""
    page = AsyncMock()
    page.content = AsyncMock(return_value=html)
    page.goto = AsyncMock()
    page.wait_for_selector = AsyncMock()
    page.route = AsyncMock()
    page.close = AsyncMock()
    return page


def _make_client_with_context(pages=None) -> PlaywrightClient:
    """Return a PlaywrightClient whose _context is pre-configured."""
    client = PlaywrightClient()
    mock_context = AsyncMock()
    if pages is None:
        pages = [_make_mock_page()]
    mock_context.new_page = AsyncMock(side_effect=pages)
    client._context = mock_context
    return client


# ---------------------------------------------------------------------------
# fetch_html
# ---------------------------------------------------------------------------

class TestFetchHtml:
    @pytest.mark.asyncio
    async def test_fetch_html_returns_page_content(self):
        expected_html = "<html><body>Hello</body></html>"
        page = _make_mock_page(html=expected_html)
        client = PlaywrightClient()

        html = await client.fetch_html(page, "https://example.com")

        assert html == expected_html

    @pytest.mark.asyncio
    async def test_fetch_html_calls_goto_with_domcontentloaded(self):
        page = _make_mock_page()
        client = PlaywrightClient()

        await client.fetch_html(page, "https://example.com")

        page.goto.assert_awaited_once()
        _, kwargs = page.goto.call_args
        assert kwargs.get("wait_until") == "domcontentloaded"

    @pytest.mark.asyncio
    async def test_fetch_html_waits_for_content_selector(self):
        page = _make_mock_page()
        client = PlaywrightClient()

        await client.fetch_html(page, "https://example.com")

        # wait_for_selector should have been called with CONTENT_READY_SELECTOR
        page.wait_for_selector.assert_awaited()
        args, _ = page.wait_for_selector.call_args
        from sf_releasenote import config
        assert args[0] == config.CONTENT_READY_SELECTOR

    @pytest.mark.asyncio
    async def test_fetch_html_continues_if_selector_not_found(self):
        """If wait_for_selector raises, fetch_html must still return HTML."""
        page = _make_mock_page(html="<html>Partial</html>")
        page.wait_for_selector = AsyncMock(side_effect=Exception("Timeout"))
        client = PlaywrightClient()

        html = await client.fetch_html(page, "https://example.com")

        assert html == "<html>Partial</html>"

    @pytest.mark.asyncio
    async def test_fetch_html_reuses_given_page_not_new_one(self):
        """fetch_html must NOT call new_page() – it reuses the passed page."""
        page = _make_mock_page()
        client = PlaywrightClient()
        client._context = AsyncMock()

        await client.fetch_html(page, "https://example.com")

        client._context.new_page.assert_not_called()


# ---------------------------------------------------------------------------
# BLOCKED_RESOURCES constant
# ---------------------------------------------------------------------------

class TestBlockedResources:
    def test_blocked_resources_is_a_set(self):
        assert isinstance(BLOCKED_RESOURCES, (set, frozenset))

    def test_blocked_resources_contains_image(self):
        assert "image" in BLOCKED_RESOURCES

    def test_blocked_resources_contains_stylesheet(self):
        assert "stylesheet" in BLOCKED_RESOURCES

    def test_blocked_resources_contains_font(self):
        assert "font" in BLOCKED_RESOURCES

    def test_blocked_resources_contains_media(self):
        assert "media" in BLOCKED_RESOURCES

    def test_document_not_blocked(self):
        """Blocking 'document' would prevent pages from loading."""
        assert "document" not in BLOCKED_RESOURCES

    def test_script_not_blocked(self):
        """Scripts should not be blocked (SPA needs them)."""
        assert "script" not in BLOCKED_RESOURCES


# ---------------------------------------------------------------------------
# _setup_page_blocking
# ---------------------------------------------------------------------------

class TestSetupPageBlocking:
    @pytest.mark.asyncio
    async def test_setup_page_blocking_registers_route(self):
        page = _make_mock_page()
        client = PlaywrightClient()

        await client._setup_page_blocking(page)

        page.route.assert_awaited_once()
        pattern, _ = page.route.call_args[0]
        assert pattern == "**/*"

    @pytest.mark.asyncio
    async def test_route_aborts_blocked_resource_types(self):
        """The route handler must abort image/stylesheet/font/media requests."""
        aborted_types = []
        continued_types = []

        async def capture_route_handler(pattern, handler):
            # Test each blocked resource type
            for rtype in BLOCKED_RESOURCES:
                mock_route = AsyncMock()
                mock_route.request = MagicMock()
                mock_route.request.resource_type = rtype
                await handler(mock_route)
                if mock_route.abort.called:
                    aborted_types.append(rtype)
            # Test a non-blocked type
            mock_route = AsyncMock()
            mock_route.request = MagicMock()
            mock_route.request.resource_type = "document"
            await handler(mock_route)
            if mock_route.continue_.called:
                continued_types.append("document")

        page = _make_mock_page()
        page.route = capture_route_handler
        client = PlaywrightClient()

        await client._setup_page_blocking(page)

        for rtype in BLOCKED_RESOURCES:
            assert rtype in aborted_types, f"{rtype} should be aborted"
        assert "document" in continued_types


# ---------------------------------------------------------------------------
# create_pages
# ---------------------------------------------------------------------------

class TestCreatePages:
    @pytest.mark.asyncio
    async def test_create_pages_returns_correct_count(self):
        pages = [_make_mock_page() for _ in range(3)]
        client = _make_client_with_context(pages=pages[:])
        # Provide enough pages for new_page calls
        client._context.new_page = AsyncMock(side_effect=pages)

        result = await client.create_pages(3)

        assert len(result) == 3

    @pytest.mark.asyncio
    async def test_create_pages_calls_new_page_n_times(self):
        n = 5
        pages = [_make_mock_page() for _ in range(n)]
        client = _make_client_with_context(pages=pages[:])
        client._context.new_page = AsyncMock(side_effect=pages)

        await client.create_pages(n)

        assert client._context.new_page.await_count == n

    @pytest.mark.asyncio
    async def test_create_pages_sets_up_blocking_on_each_page(self):
        n = 3
        pages = [_make_mock_page() for _ in range(n)]
        client = _make_client_with_context(pages=pages[:])
        client._context.new_page = AsyncMock(side_effect=pages)

        await client.create_pages(n)

        for page in pages:
            page.route.assert_awaited()

    @pytest.mark.asyncio
    async def test_create_pages_zero_returns_empty_list(self):
        client = _make_client_with_context(pages=[])
        client._context.new_page = AsyncMock(side_effect=[])

        result = await client.create_pages(0)

        assert result == []

    @pytest.mark.asyncio
    async def test_create_pages_requires_started_context(self):
        client = PlaywrightClient()
        # _context is None by default

        with pytest.raises(RuntimeError):
            await client.create_pages(1)

    @pytest.mark.asyncio
    async def test_fetch_page_still_works(self):
        """Existing fetch_page() must remain intact for backward compatibility."""
        expected_html = "<html>Old</html>"
        page = _make_mock_page(html=expected_html)

        client = PlaywrightClient()
        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=page)
        # Make wait_for_load_state not raise
        page.wait_for_load_state = AsyncMock()
        client._context = mock_context
        client._context.set_default_timeout = MagicMock()

        returned_page, html = await client.fetch_page("https://example.com")

        assert html == expected_html
        assert returned_page is page

    @pytest.mark.asyncio
    async def test_fetch_page_with_wait_selector(self):
        """fetch_page() with wait_selector calls wait_for_selector."""
        expected_html = "<html>Content</html>"
        page = _make_mock_page(html=expected_html)
        page.wait_for_load_state = AsyncMock()

        client = PlaywrightClient()
        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=page)
        client._context = mock_context

        returned_page, html = await client.fetch_page(
            "https://example.com", wait_selector="div#content"
        )

        page.wait_for_selector.assert_awaited()
        assert html == expected_html

    @pytest.mark.asyncio
    async def test_fetch_page_networkidle_timeout_continues(self):
        """fetch_page() continues when networkidle times out."""
        expected_html = "<html>Partial</html>"
        page = _make_mock_page(html=expected_html)
        page.wait_for_load_state = AsyncMock(side_effect=Exception("networkidle timeout"))

        client = PlaywrightClient()
        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=page)
        client._context = mock_context

        returned_page, html = await client.fetch_page("https://example.com")

        assert html == expected_html

    @pytest.mark.asyncio
    async def test_fetch_page_closes_page_on_exception(self):
        """fetch_page() closes the page if goto raises."""
        page = _make_mock_page()
        page.goto = AsyncMock(side_effect=Exception("Navigation failed"))
        page.wait_for_load_state = AsyncMock()

        client = PlaywrightClient()
        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=page)
        client._context = mock_context

        with pytest.raises(Exception, match="Navigation failed"):
            await client.fetch_page("https://example.com")

        page.close.assert_awaited_once()


# ---------------------------------------------------------------------------
# start / stop / new_page (mocked playwright)
# ---------------------------------------------------------------------------

class TestStartStopNewPage:
    @pytest.mark.asyncio
    async def test_new_page_raises_if_not_started(self):
        client = PlaywrightClient()
        with pytest.raises(RuntimeError):
            await client.new_page()

    @pytest.mark.asyncio
    async def test_start_sets_context(self):
        """start() must set _context to a non-None value."""
        mock_page = AsyncMock()
        mock_context = AsyncMock()
        mock_context.new_page = AsyncMock(return_value=mock_page)
        mock_context.set_default_timeout = MagicMock()

        mock_browser = AsyncMock()
        mock_browser.new_context = AsyncMock(return_value=mock_context)

        mock_chromium = AsyncMock()
        mock_chromium.launch = AsyncMock(return_value=mock_browser)

        mock_playwright = AsyncMock()
        mock_playwright.chromium = mock_chromium

        mock_pw_instance = AsyncMock()
        mock_pw_instance.start = AsyncMock(return_value=mock_playwright)

        with patch(
            "sf_releasenote.scraper.client.async_playwright",
            return_value=mock_pw_instance,
        ):
            client = PlaywrightClient()
            await client.start()

        assert client._context is not None

    @pytest.mark.asyncio
    async def test_stop_calls_close_and_stop(self):
        """stop() must close context, browser, and stop playwright."""
        client = PlaywrightClient()
        client._context = AsyncMock()
        client._browser = AsyncMock()
        client._playwright = AsyncMock()

        await client.stop()

        client._context.close.assert_awaited_once()
        client._browser.close.assert_awaited_once()
        client._playwright.stop.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_stop_handles_none_components(self):
        """stop() must not raise when components are None."""
        client = PlaywrightClient()
        # All None by default – should not raise
        await client.stop()

    @pytest.mark.asyncio
    async def test_managed_starts_and_stops(self):
        """managed() context manager must call start() then stop()."""
        client = PlaywrightClient()
        client.start = AsyncMock()
        client.stop = AsyncMock()

        async with client.managed():
            client.start.assert_awaited_once()

        client.stop.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_managed_stops_even_on_exception(self):
        """managed() must call stop() even if body raises."""
        client = PlaywrightClient()
        client.start = AsyncMock()
        client.stop = AsyncMock()

        with pytest.raises(ValueError):
            async with client.managed():
                raise ValueError("boom")

        client.stop.assert_awaited_once()
