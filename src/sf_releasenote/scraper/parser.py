"""Parse individual Salesforce Help article pages into ReleaseNote objects."""

import logging
import re
from typing import Optional

from bs4 import BeautifulSoup, Tag

from sf_releasenote import config
from sf_releasenote.models import ReleaseNote

logger = logging.getLogger(__name__)

# Selectors tried in order to find the main article content
# Salesforce Help SPA uses div#content (LWC rendered) as the primary article container
_CONTENT_SELECTORS = [
    "div#content",           # Salesforce Help SPA (primary)
    ".slds-text-longform",   # Salesforce SLDS content area
    "article",
    "[class*='article-body']",
    "[class*='articleBody']",
    ".sfdc_full_body",
    ".slds-col--padded",
    "#bodyContent",
    "main",
    "body",
]

# Salesforce often wraps content in .topicbody or similar
_BODY_SELECTORS = [
    ".topicbody",
    ".body",
    "[class*='topicBody']",
    "[class*='content']",
]

# Keys that hint at "impact" information in tables / definition lists
_IMPACT_KEYS = {
    "impact", "who", "where", "when", "availability", "user impact",
    "why", "影響", "対象", "適用条件", "可用性",
}

# Keys that hint at "editions" information
_EDITION_KEYS = {
    "edition", "editions", "available in", "available to", "エディション",
    "利用可能なエディション",
}


def _clean_text(text: str) -> str:
    """Normalize whitespace in text."""
    return re.sub(r"\s+", " ", text).strip()


def _extract_heading(soup: BeautifulSoup) -> str:
    """Extract the main heading of the article from the full soup."""
    content_div = soup.select_one("div#content, .slds-text-longform")
    search_root = content_div if content_div else soup
    return _extract_heading_from(search_root)


def _extract_heading_from(content: Tag) -> str:
    """Extract the main heading from a content tag."""
    for sel in (
        "h1.slds-text-heading_large",  # Salesforce Help SPA
        "h1",
        "h2.topictitle",
        ".topictitle",
        "h2",
        "h3",
    ):
        el = content.select_one(sel)
        if el:
            return _clean_text(el.get_text())
    return ""


def _extract_description(content: Tag) -> str:
    """Extract the main description paragraphs."""
    parts: list[str] = []
    for el in content.find_all(["p", "div"], recursive=False):
        text = _clean_text(el.get_text())
        if text and len(text) > 10:
            parts.append(text)
        if len(parts) >= 5:
            break

    if not parts:
        # Fall back: get all text
        text = _clean_text(content.get_text())
        return text[:2000]  # truncate very long content

    return " ".join(parts)[:2000]


def _extract_table_info(
    content: Tag,
) -> tuple[str, str]:
    """
    Try to extract impact and editions from info tables.

    Returns (impact, editions).
    """
    impact_parts: list[str] = []
    edition_parts: list[str] = []

    # Strategy 1: <table> rows with key/value structure
    for table in content.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            if len(cells) >= 2:
                key = _clean_text(cells[0].get_text()).lower()
                value = _clean_text(cells[1].get_text())
                if any(k in key for k in _IMPACT_KEYS):
                    impact_parts.append(value)
                elif any(k in key for k in _EDITION_KEYS):
                    edition_parts.append(value)

    # Strategy 2: <dl> definition lists
    for dl in content.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds):
            key = _clean_text(dt.get_text()).lower()
            value = _clean_text(dd.get_text())
            if any(k in key for k in _IMPACT_KEYS):
                impact_parts.append(value)
            elif any(k in key for k in _EDITION_KEYS):
                edition_parts.append(value)

    # Strategy 3: Look for specific labeled sections (div/p with label-like text)
    for el in content.find_all(["p", "div", "span"]):
        text = _clean_text(el.get_text())
        key = text.split(":")[0].lower() if ":" in text else ""
        if any(k in key for k in _IMPACT_KEYS) and ":" in text:
            impact_parts.append(text.split(":", 1)[1].strip())
        elif any(k in key for k in _EDITION_KEYS) and ":" in text:
            edition_parts.append(text.split(":", 1)[1].strip())

    impact = "; ".join(dict.fromkeys(impact_parts))[:500]
    editions = "; ".join(dict.fromkeys(edition_parts))[:300]
    return impact, editions


class ArticleParser:
    """Parses a Salesforce Help article page HTML into a ReleaseNote."""

    def parse(
        self,
        html: str,
        url: str,
        category: str,
        subcategory: str,
        version: str = config.RELEASE_VERSION,
    ) -> Optional[ReleaseNote]:
        """
        Parse *html* and return a ReleaseNote, or None on failure.
        """
        try:
            return self._parse(html, url, category, subcategory, version)
        except Exception as exc:
            logger.warning("Parse error for %s: %s", url, exc)
            return None

    def _parse(
        self,
        html: str,
        url: str,
        category: str,
        subcategory: str,
        version: str,
    ) -> Optional[ReleaseNote]:
        soup = BeautifulSoup(html, "lxml")

        # Extract article content BEFORE cleanup, because the Salesforce Help SPA
        # wraps div#content in ancestors with class names containing "toc"
        # (e.g. "desktop-and-toc-opened", "with-toc"), which would be wrongly removed.
        content: Optional[Tag] = None
        for sel in _CONTENT_SELECTORS:
            content = soup.select_one(sel)
            if content:
                logger.debug("Content selector matched: %s", sel)
                break

        if content is None:
            logger.debug("No content container found for %s", url)
            return None

        # Remove noise *within* the content block only (scripts, styles, breadcrumbs)
        for tag in content.select(
            "script, style, .slds-breadcrumb, .slds-assistive-text, "
            "[class*='breadcrumb'], [class*='feedback']"
        ):
            tag.decompose()

        # Feature name from heading inside the content block
        feature_name = _extract_heading_from(content)
        if not feature_name:
            feature_name = "(No title)"

        # Remove the heading from content to avoid duplication in description
        for heading in content.find_all(["h1", "h2", "h3"]):
            heading_text = _clean_text(heading.get_text())
            if heading_text == feature_name:
                heading.decompose()
                break

        # Extract structured data from tables / dl
        impact, editions = _extract_table_info(content)

        # Description: remaining text
        description = _extract_description(content)

        # If we still have nothing meaningful, skip
        if not description and not feature_name:
            return None

        return ReleaseNote(
            version=version,
            category=category or "General",
            subcategory=subcategory or "",
            feature_name=feature_name,
            description=description,
            impact=impact,
            editions=editions,
            url=url,
        )
