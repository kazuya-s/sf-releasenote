"""JSON exporter with metadata."""

import dataclasses
import json
import logging
from pathlib import Path

from sf_releasenote.exporters.base import BaseExporter
from sf_releasenote.models import ScrapingResult

logger = logging.getLogger(__name__)


class _DataclassEncoder(json.JSONEncoder):
    def default(self, obj):
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return dataclasses.asdict(obj)
        return super().default(obj)


class JsonExporter(BaseExporter):
    """Exports scraping results to a JSON file with metadata envelope."""

    extension = "json"

    def _write(self, result: ScrapingResult, path: Path) -> None:
        payload = {
            "metadata": {
                "version": result.version,
                "fetched_at": result.fetched_at.isoformat(),
                "total_count": result.total_count,
                "error_count": result.error_count,
            },
            "notes": [dataclasses.asdict(note) for note in result.notes],
        }

        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        logger.debug("JSON: wrote %d records", result.total_count)
