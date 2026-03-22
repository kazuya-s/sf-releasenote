"""CSV exporter with UTF-8 BOM for Excel compatibility."""

import csv
import logging
from pathlib import Path

from sf_releasenote import config
from sf_releasenote.exporters.base import BaseExporter
from sf_releasenote.exporters.excel import _safe_cell_value
from sf_releasenote.models import ScrapingResult

logger = logging.getLogger(__name__)

_HEADERS = [header for header, _, _ in config.EXCEL_COLUMNS]
_FIELDS = [field for _, field, _ in config.EXCEL_COLUMNS]


class CsvExporter(BaseExporter):
    """Exports scraping results to a UTF-8 BOM CSV file."""

    extension = "csv"

    def _write(self, result: ScrapingResult, path: Path) -> None:
        # utf-8-sig adds the BOM automatically
        with path.open("w", newline="", encoding=config.CSV_ENCODING) as f:
            writer = csv.writer(f)
            writer.writerow(_HEADERS)
            for note in result.notes:
                writer.writerow(
                    [_safe_cell_value(str(getattr(note, field, ""))) for field in _FIELDS]
                )

        logger.debug("CSV: wrote %d rows", result.total_count)
