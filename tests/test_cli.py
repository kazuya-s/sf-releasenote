"""Tests for cli.py – --concurrency option."""

import pytest
from sf_releasenote import config
from sf_releasenote.cli import _build_parser


class TestConcurrencyArgument:
    def test_concurrency_argument_exists(self):
        parser = _build_parser()
        args = parser.parse_args([])
        assert hasattr(args, "concurrency")

    def test_concurrency_default_matches_config(self):
        parser = _build_parser()
        args = parser.parse_args([])
        assert args.concurrency == config.CONCURRENCY

    def test_concurrency_can_be_set_via_cli(self):
        parser = _build_parser()
        args = parser.parse_args(["--concurrency", "8"])
        assert args.concurrency == 8

    def test_concurrency_is_int(self):
        parser = _build_parser()
        args = parser.parse_args(["--concurrency", "2"])
        assert isinstance(args.concurrency, int)

    def test_concurrency_appears_in_help(self):
        parser = _build_parser()
        help_text = parser.format_help()
        assert "concurrency" in help_text.lower()

    def test_concurrency_invalid_string_raises(self):
        parser = _build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args(["--concurrency", "not-a-number"])
