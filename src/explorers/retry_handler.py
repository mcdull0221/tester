"""Retry Handler — automatic retry on failure."""
from __future__ import annotations
from loguru import logger


class RetryHandler:
    """Handle automatic retry on step failure."""

    def __init__(self, max_retries: int = 3):
        self.max_retries = max_retries
        self.retry_count = 0
        self.last_error = ""

    def should_retry(self) -> bool:
        """Check if should retry."""
        return self.retry_count < self.max_retries

    def record_attempt(self, success: bool, error: str = ""):
        """Record an attempt."""
        if not success:
            self.retry_count += 1
            self.last_error = error
            logger.warning(f"[Retry] Attempt {self.retry_count}/{self.max_retries} failed: {error[:50]}")

    def get_retry_strategy(self) -> dict:
        """Get retry strategy based on attempt count."""
        if self.retry_count == 0:
            return {"delay": 1, "use_vl_fallback": False}
        elif self.retry_count == 1:
            return {"delay": 2, "use_vl_fallback": True}
        else:
            return {"delay": 3, "use_vl_fallback": True}

    def reset(self):
        """Reset retry counter."""
        self.retry_count = 0
        self.last_error = ""
