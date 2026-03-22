"""Navigate the Salesforce Help TOC and collect release-note URLs."""

import asyncio
import logging
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from sf_releasenote import config
from sf_releasenote.scraper.client import PlaywrightClient

logger = logging.getLogger(__name__)

# Selectors to try for the TOC / navigation panel (Salesforce Help SPA)
_TOC_SELECTORS = [
    "ul.toc-list",
    "nav[class*='toc']",
    "[class*='leftNav']",
    "[class*='side-nav']",
    "[class*='sideNav']",
    "ul.nav-list",
    ".article-body ul",          # fallback: links inside article body
]

_ARTICLE_CONTENT_SELECTORS = [
    "article",
    "[class*='article-body']",
    "[class*='articleBody']",
    ".slds-col--padded",
    "main",
    "#bodyContent",
    ".sfdc_full_body",
    "body",
]


def _make_article_url(article_id: str, language: str = "ja") -> str:
    """Build a help.salesforce.com articleView URL."""
    return (
        f"{config.BASE_URL}/s/articleView"
        f"?id={article_id}&release={config.RELEASE_NUMBER}&type=5&language={language}"
    )


def _extract_article_id(href: str) -> str | None:
    """Extract the `id` query param from a Salesforce help URL."""
    try:
        parsed = urlparse(href)
        params = parse_qs(parsed.query)
        ids = params.get("id", [])
        if ids:
            return ids[0]
        # Sometimes id is embedded in the path-like fragment
        # e.g. /s/articleView?...#release-notes.rn_apex.htm
        fragment = parsed.fragment
        if fragment and fragment.startswith("release-notes."):
            return fragment
    except (ValueError, KeyError):
        pass
    return None


def _is_release_note_link(href: str) -> bool:
    """Return True if the URL points to a release-note article."""
    return "release-notes." in href and "salesforce_release_notes" not in href


class Navigator:
    """Collects release note article URLs from the TOC of the index page."""

    def __init__(self, client: PlaywrightClient, language: str = "ja") -> None:
        self._client = client
        self._language = language
        self._index_url = (
            config.RELEASE_NOTES_URL_JA
            if language == "ja"
            else config.RELEASE_NOTES_URL_EN
        )

    # ── Public API ────────────────────────────────────────────────────────────

    async def collect_article_urls(self) -> list[tuple[str, str, str]]:
        """
        Load the index page and return a list of
        (category, subcategory, url) tuples.
        """
        logger.info("Loading index page: %s", self._index_url)
        page, html = await self._client.fetch_page(
            self._index_url,
            wait_selector=None,
        )

        # Extra wait for SPA navigation component
        await asyncio.sleep(config.SPA_EXTRA_WAIT_SECONDS)
        html = await page.content()
        await page.close()

        articles = self._parse_toc(html, self._index_url)

        if not articles:
            logger.warning(
                "No TOC links found via static parse – trying JS evaluation"
            )
            articles = await self._collect_via_js(self._index_url)

        if not articles:
            # Last resort: fall back to English
            if self._language == "ja":
                logger.warning("Falling back to English index page")
                self._index_url = config.RELEASE_NOTES_URL_EN
                self._language = "en_US"
                return await self.collect_article_urls()

        logger.info("Collected %d article URLs from TOC", len(articles))
        return articles

    # ── Private helpers ───────────────────────────────────────────────────────

    def _parse_toc(
        self, html: str, base_url: str
    ) -> list[tuple[str, str, str]]:
        """Parse static HTML and extract TOC links using aria-level hierarchy."""
        soup = BeautifulSoup(html, "lxml")
        results: list[tuple[str, str, str]] = []
        seen: set[str] = set()

        # Salesforce Help TOC uses li[aria-level] attributes:
        # aria-level="1": root (release notes title)
        # aria-level="2": top-level category
        # aria-level="3": subcategory
        # aria-level="4+": individual feature articles
        all_lis = soup.find_all("li", attrs={"aria-level": True})

        if all_lis:
            logger.debug("Using aria-level TOC parsing (%d li items)", len(all_lis))
            current_category = "General"
            current_subcategory = ""

            for li in all_lis:
                level_str = li.get("aria-level", "0")
                try:
                    level = int(level_str)
                except ValueError:
                    continue

                link = li.find("a", href=True)
                if not link:
                    continue

                href = link.get("href", "")
                text = link.get_text(strip=True)

                if level == 2:
                    # Top-level category - update current_category
                    current_category = text
                    current_subcategory = ""
                    # Also add as an article if it's a release-notes link
                    if _is_release_note_link(href):
                        article_id = _extract_article_id(href)
                        full_url = (
                            _make_article_url(article_id, self._language)
                            if article_id
                            else urljoin(base_url, href)
                        )
                        if full_url not in seen:
                            seen.add(full_url)
                            results.append((current_category, "", full_url))

                elif level == 3:
                    # Subcategory - update current_subcategory
                    current_subcategory = text
                    if _is_release_note_link(href):
                        article_id = _extract_article_id(href)
                        full_url = (
                            _make_article_url(article_id, self._language)
                            if article_id
                            else urljoin(base_url, href)
                        )
                        if full_url not in seen:
                            seen.add(full_url)
                            results.append((current_category, current_subcategory, full_url))

                elif level >= 4:
                    # Individual feature article
                    if not _is_release_note_link(href):
                        continue
                    article_id = _extract_article_id(href)
                    full_url = (
                        _make_article_url(article_id, self._language)
                        if article_id
                        else urljoin(base_url, href)
                    )
                    if full_url in seen:
                        continue
                    seen.add(full_url)
                    results.append((current_category, current_subcategory, full_url))

            return results

        # Fallback: find any <a> tag with a release-notes id
        logger.debug("aria-level not found, falling back to link scan")
        all_links = soup.find_all("a", href=True)
        current_category = "General"
        current_subcategory = ""

        for link in all_links:
            href = link.get("href", "")
            if not _is_release_note_link(href):
                continue

            article_id = _extract_article_id(href)
            full_url = (
                _make_article_url(article_id, self._language)
                if article_id
                else urljoin(base_url, href)
            )
            if full_url in seen:
                continue
            seen.add(full_url)
            results.append((current_category, current_subcategory, full_url))

        return results

    async def _collect_via_js(
        self, index_url: str
    ) -> list[tuple[str, str, str]]:
        """Use Playwright JS evaluation to extract links from rendered DOM."""
        page, _ = await self._client.fetch_page(index_url)
        try:
            # Expand all collapsed TOC items if any
            try:
                await page.evaluate(
                    """() => {
                        document.querySelectorAll('[aria-expanded="false"]')
                          .forEach(el => el.click());
                    }"""
                )
                await asyncio.sleep(1)
            except Exception as exc:
                logger.debug("Could not expand TOC items: %s", exc)

            # Collect all a[href] that look like release-note links
            links: list[dict] = await page.evaluate(
                """() => {
                    const links = [];
                    document.querySelectorAll('a[href]').forEach(a => {
                        const href = a.getAttribute('href');
                        if (href && href.includes('release-notes.') &&
                                !href.includes('salesforce_release_notes')) {
                            let category = '';
                            let subcategory = '';
                            // Walk up to find list hierarchy
                            let li = a.closest('li');
                            if (li) {
                                let parent = li.parentElement;
                                while (parent && parent.tagName !== 'UL') {
                                    parent = parent.parentElement;
                                }
                                if (parent) {
                                    let parentLi = parent.closest('li');
                                    if (parentLi) {
                                        let catEl = parentLi.querySelector('a');
                                        category = catEl ? catEl.textContent.trim() : '';
                                    }
                                }
                                let subLi = li.parentElement
                                    ? li.parentElement.closest('li') : null;
                                if (subLi && subLi !== li) {
                                    let subEl = subLi.querySelector('a');
                                    subcategory = subEl ? subEl.textContent.trim() : '';
                                }
                            }
                            links.push({
                                href: href,
                                text: a.textContent.trim(),
                                category: category,
                                subcategory: subcategory
                            });
                        }
                    });
                    return links;
                }"""
            )

            results: list[tuple[str, str, str]] = []
            seen: set[str] = set()
            for item in links:
                href = item.get("href", "")
                article_id = _extract_article_id(href)
                if article_id:
                    full_url = _make_article_url(article_id, self._language)
                else:
                    full_url = urljoin(index_url, href)

                if full_url in seen:
                    continue
                seen.add(full_url)

                category = item.get("category") or item.get("text") or "General"
                subcategory = item.get("subcategory", "")
                results.append((category, subcategory, full_url))

            return results
        finally:
            await page.close()
