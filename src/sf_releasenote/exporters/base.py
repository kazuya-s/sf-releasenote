"""Abstract base class for all exporters."""

import logging
from abc import ABC, abstractmethod
from pathlib import Path

from sf_releasenote.models import ScrapingResult

logger = logging.getLogger(__name__)


class BaseExporter(ABC):
    """Base exporter interface."""

    #: File extension produced by this exporter (without leading dot)
    extension: str = ""

    def export(self, result: ScrapingResult, output_dir: Path, stem: str) -> Path:
        """
        Export *result* to *output_dir / stem.<extension>*.

        Returns the path of the created file.
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = (output_dir / f"{stem}.{self.extension}").resolve()
        if not str(output_path).startswith(str(output_dir.resolve())):
            raise ValueError(
                f"Resolved output path escapes the output directory: {output_path}"
            )
        logger.info("Exporting to %s", output_path)
        self._write(result, output_path)
        logger.info("Wrote %s (%d bytes)", output_path, output_path.stat().st_size)
        return output_path

    @abstractmethod
    def _write(self, result: ScrapingResult, path: Path) -> None:
        """Subclasses implement this to write the actual file."""
