"""Playwright async browser client."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)
from playwright.async_api import (
    TimeoutError as PlaywrightTimeoutError,
)

from sf_releasenote import config

logger = logging.getLogger(__name__)

# Resource types to block for faster page loading
BLOCKED_RESOURCES: frozenset[str] = frozenset({"image", "font", "media"})


class PlaywrightClient:
    """Manages a Playwright browser instance for scraping."""

    def __init__(
        self,
        headless: bool = True,
        timeout_ms: int = config.PAGE_LOAD_TIMEOUT_MS,
    ) -> None:
        self._headless = headless
        self._timeout_ms = timeout_ms
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    async def start(self) -> None:
        """Launch browser and create context."""
        self._playwright = await async_playwright().start()
        launch_args = [
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
        ]
        if os.getenv("CI") or os.getenv("PLAYWRIGHT_NO_SANDBOX"):
            launch_args.insert(0, "--no-sandbox")
            logger.warning(
                "Chromium sandbox disabled (CI/PLAYWRIGHT_NO_SANDBOX). "
                "Do not scrape untrusted sites in this mode."
            )
        self._browser = await self._playwright.chromium.launch(
            headless=self._headless,
            args=launch_args,
        )
        self._context = await self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 900},
            locale="ja-JP",
        )
        self._context.set_default_timeout(self._timeout_ms)
        logger.info("Browser started (headless=%s)", self._headless)

    async def stop(self) -> None:
        """Close browser and Playwright."""
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("Browser stopped")

    async def new_page(self) -> Page:
        """Open a new browser tab."""
        if self._context is None:
            raise RuntimeError("Client not started. Call start() first.")
        return await self._context.new_page()

    async def fetch_page(
        self,
        url: str,
        wait_selector: Optional[str] = None,
        wait_timeout_ms: int = config.CONTENT_WAIT_TIMEOUT_MS,
    ) -> tuple[Page, str]:
        """
        Navigate to *url* and return (page, html).

        Waits for network idle then optionally waits for *wait_selector*.
        """
        page = await self.new_page()
        try:
            logger.debug("Fetching %s", url)
            await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=self._timeout_ms,
            )
            # Give SPA scripts a chance to run
            try:
                await page.wait_for_load_state(
                    "networkidle", timeout=config.NETWORK_IDLE_TIMEOUT_MS
                )
            except PlaywrightTimeoutError:
                # networkidle might time out on pages with background polling
                logger.debug("networkidle timed out for %s, continuing", url)

            if wait_selector:
                try:
                    await page.wait_for_selector(
                        wait_selector, timeout=wait_timeout_ms
                    )
                except PlaywrightTimeoutError:
                    logger.debug(
                        "Selector '%s' not found on %s", wait_selector, url
                    )

            html = await page.content()
            return page, html
        except Exception:
            await page.close()
            raise

    async def fetch_html(self, page: Page, url: str) -> str:
        """
        Reuse an existing Page object to fetch HTML from *url*.

        Navigates to the URL using domcontentloaded, waits for the content
        selector, and returns the page HTML.  If the selector is not found
        (e.g. timeout) the current HTML is returned anyway.
        """
        logger.debug("fetch_html %s", url)
        await page.goto(url, wait_until="load", timeout=self._timeout_ms)
        try:
            await page.wait_for_selector(
                config.CONTENT_READY_SELECTOR, timeout=config.CONTENT_WAIT_TIMEOUT_MS
            )
        except PlaywrightTimeoutError:
            # Selector not found – wait for load state to ensure the page is
            # no longer navigating before calling page.content()
            try:
                await page.wait_for_load_state("load", timeout=5_000)
            except PlaywrightTimeoutError:
                pass
        # Retry page.content() briefly if the page is still mid-navigation
        for _attempt in range(3):
            try:
                return await page.content()
            except Exception as exc:
                if "navigating" in str(exc).lower() and _attempt < 2:
                    await asyncio.sleep(1)
                else:
                    raise

    async def _setup_page_blocking(self, page: Page) -> None:
        """Register a route handler that aborts image/CSS/font/media requests."""

        async def block_route(route):
            if route.request.resource_type in BLOCKED_RESOURCES:
                await route.abort()
            else:
                await route.continue_()

        await page.route("**/*", block_route)

    async def create_pages(self, count: int) -> list[Page]:
        """
        Create *count* new browser pages, each with resource blocking enabled.

        Returns the list of ready-to-use Page objects.
        """
        if self._context is None:
            raise RuntimeError("Client not started. Call start() first.")
        pages: list[Page] = []
        for _ in range(count):
            page = await self.new_page()
            await self._setup_page_blocking(page)
            pages.append(page)
        return pages

    @asynccontextmanager
    async def managed(self) -> AsyncGenerator["PlaywrightClient", None]:
        """Context-manager that starts/stops the client automatically."""
        await self.start()
        try:
            yield self
        finally:
            await self.stop()
