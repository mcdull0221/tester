"""Lightweight Playwright-based SPA page content renderer.

Used by RequirementReviewAgent to fetch content from JavaScript-rendered
pages (modao.cc prototypes, React/Vue SPAs) that httpx cannot read.
"""

from playwright.sync_api import sync_playwright


class SPAFetcher:
    """Render a SPA page in headless Chromium and return its HTML."""

    def fetch(
        self,
        url: str,
        *,
        timeout: int = 30,
        wait_until: str = "load",
        settle_ms: int = 2000,
    ) -> str:
        """Navigate to *url*, wait for rendering, return page HTML.

        Args:
            url: Target page URL.
            timeout: Navigation timeout in seconds.
            wait_until: Playwright wait_until strategy (default "load").
            settle_ms: Extra settle time for lazy-loaded / animated content.

        Returns:
            Rendered HTML string, or empty string on failure.
        """
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    page.goto(url, wait_until=wait_until, timeout=timeout * 1000)
                    page.wait_for_timeout(settle_ms)
                    return page.content()
                finally:
                    browser.close()
        except Exception:
            return ""


# Module-level singleton — Playwright startup is expensive (~2s),
# but we create a fresh browser per fetch so there's no state to share.
spa_fetcher = SPAFetcher()
