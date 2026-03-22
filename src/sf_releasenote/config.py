"""Configuration constants for sf-releasenote."""

# ── Release Notes URLs ────────────────────────────────────────────────────────
RELEASE_VERSION = "Spring '26"
RELEASE_NUMBER = "260"

BASE_URL = "https://help.salesforce.com"
RELEASE_NOTES_BASE_ID = "release-notes.salesforce_release_notes.htm"

# Try Japanese first, fall back to English
RELEASE_NOTES_URL_JA = (
    f"{BASE_URL}/s/articleView"
    f"?id={RELEASE_NOTES_BASE_ID}&release={RELEASE_NUMBER}&type=5&language=ja"
)
RELEASE_NOTES_URL_EN = (
    f"{BASE_URL}/s/articleView"
    f"?id={RELEASE_NOTES_BASE_ID}&release={RELEASE_NUMBER}&type=5&language=en_US"
)

# ── Scraping settings ─────────────────────────────────────────────────────────
REQUEST_INTERVAL_SECONDS = 0.5      # Polite interval between page loads
PAGE_LOAD_TIMEOUT_MS = 60_000       # 60 s
CONTENT_WAIT_TIMEOUT_MS = 8_000     # 8 s – selector wait (replaces networkidle)

# Playwright network idle wait after page load
NETWORK_IDLE_TIMEOUT_MS = 15_000
SPA_EXTRA_WAIT_SECONDS = 3          # Extra wait for SPA to finish rendering TOC

# Maximum pages to scrape (0 = unlimited, use for quick test)
MAX_PAGES = 0

# ── Parallel scraping settings ─────────────────────────────────────────────────
CONCURRENCY = 4                          # Default number of parallel workers
MAX_RETRIES = 3                          # Max retries on timeout errors
CONTENT_READY_SELECTOR = "div#content"   # Selector used to confirm page is loaded

# ── Selectors (Salesforce Help SPA) ──────────────────────────────────────────
# Main article content container
ARTICLE_CONTAINER_SELECTOR = "article, .slds-col, [data-key], .sfdc_full_body"

# TOC / navigation sidebar
TOC_SELECTOR = (
    "ul.toc-list, nav.toc, [class*='toc'], [class*='leftNav'], "
    "[class*='side-nav'], ul.side-nav, ul.nav-list"
)

# Links inside the TOC
TOC_LINK_SELECTOR = "a[href*='release-notes']"

# Article heading
HEADING_SELECTOR = "h1, h2.topictitle, .topictitle"

# ── Excel styling ─────────────────────────────────────────────────────────────
EXCEL_HEADER_FILL_COLOR = "4472C4"     # Blue header
EXCEL_HEADER_FONT_COLOR = "FFFFFF"     # White text
EXCEL_ALT_ROW_COLOR = "E8F0FE"        # Light blue alternate row
EXCEL_MAX_COL_WIDTH = 80
EXCEL_MIN_COL_WIDTH = 10

# Column definitions: (header_name, field_name, width_hint)
EXCEL_COLUMNS: list[tuple[str, str, int]] = [
    ("カテゴリ", "category", 20),
    ("サブカテゴリ", "subcategory", 25),
    ("機能名", "feature_name", 40),
    ("説明", "description", 60),
    ("影響度", "impact", 20),
    ("対象エディション", "editions", 25),
    ("URL", "url", 60),
]

# ── CSV settings ──────────────────────────────────────────────────────────────
CSV_ENCODING = "utf-8-sig"   # UTF-8 with BOM for Excel compatibility

# ── Output ────────────────────────────────────────────────────────────────────
DEFAULT_OUTPUT_DIR = "./output"
OUTPUT_FILE_STEM = "sf_spring26_releasenotes"
