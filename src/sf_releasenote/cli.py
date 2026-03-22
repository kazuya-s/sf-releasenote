"""Command-line interface for sf-releasenote."""

import argparse
import asyncio
import logging
import re
import sys
from pathlib import Path

from sf_releasenote import config
from sf_releasenote.exporters.csv_exporter import CsvExporter
from sf_releasenote.exporters.excel import ExcelExporter
from sf_releasenote.exporters.json_exporter import JsonExporter
from sf_releasenote.scraper_runner import run_scraper

logger = logging.getLogger(__name__)

_STEM_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
_MAX_CONCURRENCY = 32


def _valid_stem(value: str) -> str:
    """Argparse type validator for --stem: only safe filename characters allowed."""
    if not _STEM_PATTERN.match(value):
        raise argparse.ArgumentTypeError(
            f"--stem must contain only alphanumeric characters, hyphens, and "
            f"underscores (no path separators). Got: {value!r}"
        )
    return value


def _non_negative_int(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError(f"Value must be >= 0, got {n}")
    return n


def _non_negative_float(value: str) -> float:
    f = float(value)
    if f < 0:
        raise argparse.ArgumentTypeError(f"Value must be >= 0, got {f}")
    return f


_EXPORTERS = {
    "excel": ExcelExporter(),
    "csv": CsvExporter(),
    "json": JsonExporter(),
}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sf-releasenote",
        description="Salesforce Spring '26 release notes scraper and exporter",
    )
    p.add_argument(
        "--format",
        choices=["excel", "csv", "json", "all"],
        default="all",
        help="Output format (default: all)",
    )
    p.add_argument(
        "--output",
        default=config.DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {config.DEFAULT_OUTPUT_DIR})",
    )
    p.add_argument(
        "--language",
        choices=["ja", "en_US"],
        default="ja",
        help="Language preference: 'ja' (Japanese, default) or 'en_US' (English)",
    )
    p.add_argument(
        "--max-pages",
        type=_non_negative_int,
        default=config.MAX_PAGES,
        help=(
            "Maximum number of article pages to fetch "
            "(0 = unlimited, default: %(default)s)"
        ),
    )
    p.add_argument(
        "--interval",
        type=_non_negative_float,
        default=config.REQUEST_INTERVAL_SECONDS,
        help="Seconds between requests (default: %(default)s)",
    )
    p.add_argument(
        "--concurrency",
        type=int,
        default=config.CONCURRENCY,
        choices=range(1, _MAX_CONCURRENCY + 1),
        metavar=f"[1-{_MAX_CONCURRENCY}]",
        help=f"Number of parallel workers (default: %(default)s, max: {_MAX_CONCURRENCY})",
    )
    p.add_argument(
        "--no-headless",
        action="store_true",
        help="Show browser window (for debugging)",
    )
    p.add_argument(
        "--stem",
        type=_valid_stem,
        default=config.OUTPUT_FILE_STEM,
        help=(
            "Output file stem (alphanumeric/hyphens/underscores only, "
            f"default: {config.OUTPUT_FILE_STEM})"
        ),
    )
    p.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable DEBUG logging",
    )
    return p


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Reduce playwright noise
    for noisy in ("playwright", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def _async_main(args: argparse.Namespace) -> int:
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Starting Salesforce Spring '26 release notes scraper")
    logger.info("Output dir : %s", output_dir)
    logger.info("Language   : %s", args.language)
    logger.info("Format     : %s", args.format)

    # Run scraper
    result = await run_scraper(
        language=args.language,
        max_pages=args.max_pages,
        interval=args.interval,
        headless=not args.no_headless,
        concurrency=args.concurrency,
    )

    if result.total_count == 0:
        logger.error("No release notes were collected. Aborting export.")
        print(result.summary())
        return 1

    print(result.summary())

    # Export
    formats = (
        list(_EXPORTERS.keys()) if args.format == "all" else [args.format]
    )
    created_files: list[Path] = []
    for fmt in formats:
        exporter = _EXPORTERS[fmt]
        try:
            out_path = exporter.export(result, output_dir, args.stem)
            created_files.append(out_path)
        except Exception as exc:
            logger.error("Export failed [%s]: %s", fmt, exc)

    if created_files:
        print("\nCreated files:")
        for f in created_files:
            print(f"  {f}")
        return 0
    else:
        logger.error("All exports failed.")
        return 1


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    _setup_logging(args.verbose)

    try:
        exit_code = asyncio.run(_async_main(args))
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        exit_code = 130

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
