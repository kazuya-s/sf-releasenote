"""High-level scraping orchestrator – parallel worker implementation."""

import asyncio
import logging
import time
from typing import Optional

from playwright.async_api import Page

from sf_releasenote import config
from sf_releasenote.models import ReleaseNote, ScrapingResult
from sf_releasenote.scraper.client import PlaywrightClient
from sf_releasenote.scraper.navigator import Navigator
from sf_releasenote.scraper.parser import ArticleParser

logger = logging.getLogger(__name__)


async def _fetch_with_retry(
    client: PlaywrightClient,
    page: Page,
    url: str,
    max_retries: int = config.MAX_RETRIES,
) -> str:
    """
    Fetch HTML from *url* using *page*, retrying up to *max_retries* times.

    Uses exponential back-off: 2^attempt seconds between retries (2 s, 4 s, 8 s).
    Raises the last exception if all attempts are exhausted.

    If the page is closed or crashed between retries, raises RuntimeError immediately
    rather than attempting to navigate a broken page object.
    """
    if max_retries < 1:
        raise ValueError(f"max_retries must be >= 1, got {max_retries}")
    for attempt in range(1, max_retries + 1):
        try:
            return await client.fetch_html(page, url)
        except Exception as exc:
            if attempt == max_retries:
                raise
            # A closed/crashed page cannot be recovered by retrying – fail fast.
            if page.is_closed():
                raise RuntimeError(
                    f"Page is closed after error, cannot retry {url}"
                ) from exc
            wait = 2 ** attempt  # 2 s, 4 s, 8 s
            logger.warning("Retry %d/%d for %s: %s", attempt, max_retries, url, exc)
            await asyncio.sleep(wait)


async def run_scraper(
    language: str = "ja",
    max_pages: int = config.MAX_PAGES,
    interval: float = config.REQUEST_INTERVAL_SECONDS,
    headless: bool = True,
    concurrency: int = config.CONCURRENCY,
) -> ScrapingResult:
    """
    Full scraping run: collect URLs → fetch in parallel → parse → return results.

    Args:
        language: "ja" for Japanese, "en_US" for English.
        max_pages: Maximum number of article pages to fetch (0 = all).
        interval: Seconds to wait between requests per worker.
        headless: Run browser in headless mode.
        concurrency: Number of parallel worker coroutines / browser tabs.
    """
    result = ScrapingResult(version=config.RELEASE_VERSION)
    parser = ArticleParser()

    async with PlaywrightClient(headless=headless).managed() as client:
        # ── Step 1: Collect article URLs ──────────────────────────────────────
        navigator = Navigator(client, language=language)
        try:
            article_urls = await navigator.collect_article_urls()
        except Exception as exc:
            logger.error("Failed to collect article URLs: %s", exc)
            result.add_error(f"TOC collection failed: {exc}")
            return result

        if not article_urls:
            logger.warning("No article URLs collected – check selectors / network")
            result.add_error("No article URLs found. Site may have changed structure.")
            return result

        if max_pages > 0:
            article_urls = article_urls[:max_pages]
            logger.info("Limiting to %d pages (max_pages setting)", max_pages)

        total = len(article_urls)
        logger.info("Will fetch %d article pages with %d workers", total, concurrency)

        # ── Step 2: Parallel scraping via asyncio.Queue + N workers ───────────
        queue: asyncio.Queue = asyncio.Queue()
        for toc_index, (category, subcategory, url) in enumerate(article_urls):
            await queue.put((toc_index, category, subcategory, url))

        # results_dict preserves TOC order
        results_dict: dict[int, Optional[ReleaseNote]] = {}
        errors: list[tuple[str, str]] = []

        # Create N dedicated browser pages (one per worker)
        actual_concurrency = min(concurrency, total)
        pages = await client.create_pages(actual_concurrency)

        start_time = time.monotonic()
        processed_count = 0

        async def worker(worker_id: int, page) -> None:
            nonlocal processed_count
            while True:
                try:
                    toc_index, category, subcategory, url = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                try:
                    # toc_index is 0-based; display 1-based position as toc_index+1
                    logger.info("[W%d][%d/%d] %s", worker_id, toc_index + 1, total, url)
                    html = await _fetch_with_retry(client, page, url)

                    note = parser.parse(
                        html=html,
                        url=url,
                        category=category,
                        subcategory=subcategory,
                        version=config.RELEASE_VERSION,
                    )

                    results_dict[toc_index] = note
                    if note is None:
                        logger.debug("Parser returned None for %s – skipping", url)
                        errors.append((f"Parser returned no data for {url}", url))

                except Exception as exc:
                    logger.warning("[W%d] Error fetching %s: %s", worker_id, url, exc)
                    results_dict[toc_index] = None
                    errors.append((str(exc), url))

                finally:
                    processed_count += 1
                    queue.task_done()

                    # Progress summary every 100 pages
                    if processed_count % 100 == 0:
                        elapsed = time.monotonic() - start_time
                        rate = processed_count / elapsed if elapsed > 0 else 0
                        remaining = (total - processed_count) / rate if rate > 0 else 0
                        logger.info(
                            "Progress: %d/%d (%.1f pages/s, ~%.0f s remaining)",
                            processed_count,
                            total,
                            rate,
                            remaining,
                        )

                    if not queue.empty():
                        await asyncio.sleep(interval)

        # Launch all workers concurrently
        await asyncio.gather(
            *(worker(i + 1, pages[i]) for i in range(actual_concurrency))
        )

        # Close all pages after scraping
        for page in pages:
            try:
                await page.close()
            except Exception as exc:
                logger.debug("Failed to close page: %s", exc)

        # Collect errors into result
        for error_msg, url in errors:
            result.add_error(error_msg, url)

        # Rebuild results in TOC order
        for toc_index in sorted(results_dict.keys()):
            note = results_dict[toc_index]
            if note is not None:
                result.add_note(note)

    logger.info(result.summary())
    return result
