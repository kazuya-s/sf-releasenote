"""Data models for Salesforce release notes."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class ReleaseNote:
    """Represents a single Salesforce release note entry."""

    version: str           # e.g. "Spring '26"
    category: str          # Top-level category name
    subcategory: str       # Sub-category name
    feature_name: str      # Feature/functionality name
    description: str       # Description text
    impact: str            # Impact level / applicability conditions
    editions: str          # Target editions
    url: str               # Source page URL


@dataclass
class ScrapingResult:
    """Aggregated result from a scraping session."""

    version: str
    notes: list[ReleaseNote] = field(default_factory=list)
    fetched_at: datetime = field(default_factory=datetime.now)
    errors: list[str] = field(default_factory=list)
    skipped_urls: list[str] = field(default_factory=list)

    @property
    def total_count(self) -> int:
        return len(self.notes)

    @property
    def error_count(self) -> int:
        return len(self.errors)

    def add_note(self, note: ReleaseNote) -> None:
        self.notes.append(note)

    def add_error(self, error: str, url: Optional[str] = None) -> None:
        msg = f"{error} [URL: {url}]" if url else str(error)
        self.errors.append(msg)
        if url:
            self.skipped_urls.append(url)

    def summary(self) -> str:
        lines = [
            "=== Scraping Summary ===",
            f"Version    : {self.version}",
            f"Fetched at : {self.fetched_at.isoformat()}",
            f"Total notes: {self.total_count}",
            f"Errors     : {self.error_count}",
        ]
        if self.errors:
            lines.append("\nErrors:")
            for err in self.errors:
                lines.append(f"  - {err}")
        return "\n".join(lines)
