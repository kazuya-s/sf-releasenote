"""Tests for config.py constants added in the speed-up plan."""

from sf_releasenote import config


class TestSpeedUpConstants:
    def test_concurrency_default_is_4(self):
        assert config.CONCURRENCY == 4

    def test_max_retries_is_3(self):
        assert config.MAX_RETRIES == 3

    def test_content_ready_selector_targets_div_content(self):
        assert config.CONTENT_READY_SELECTOR == "div#content"

    def test_request_interval_reduced(self):
        """Interval must be <= 0.5 s for speed-up goal."""
        assert config.REQUEST_INTERVAL_SECONDS <= 0.5

    def test_content_wait_timeout_reduced(self):
        """Content wait timeout reduced from 30 s to 8 s."""
        assert config.CONTENT_WAIT_TIMEOUT_MS == 8_000
