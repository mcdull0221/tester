"""Tests for RetryHandler."""
import pytest
from src.explorers.retry_handler import RetryHandler


class TestRetryHandler:
    def test_initialization(self):
        handler = RetryHandler(max_retries=3)
        assert handler.max_retries == 3
        assert handler.retry_count == 0

    def test_should_retry(self):
        handler = RetryHandler(max_retries=3)
        assert handler.should_retry() is True
        handler.retry_count = 2
        assert handler.should_retry() is True
        handler.retry_count = 3
        assert handler.should_retry() is False

    def test_record_attempt(self):
        handler = RetryHandler(max_retries=3)
        handler.record_attempt(success=False)
        assert handler.retry_count == 1
        handler.record_attempt(success=True)
        assert handler.retry_count == 1

    def test_get_retry_strategy(self):
        handler = RetryHandler(max_retries=3)
        strategy = handler.get_retry_strategy()
        assert "delay" in strategy
        assert "use_vl_fallback" in strategy
