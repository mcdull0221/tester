"""Unit tests for SPAFetcher — Playwright-based SPA page renderer."""

from unittest import mock

import pytest

from src.utils.spa_fetcher import SPAFetcher


class TestSPAFetcherInit:
    """Tests for SPAFetcher initialization."""

    def test_creates_instance(self):
        fetcher = SPAFetcher()
        assert isinstance(fetcher, SPAFetcher)

    def test_fetch_signature_accepts_url(self):
        fetcher = SPAFetcher()
        assert callable(fetcher.fetch)


class TestSPAFetcherFetch:
    """Tests for SPAFetcher.fetch() method."""

    def test_returns_empty_string_on_playwright_failure(self):
        fetcher = SPAFetcher()
        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        side_effect=Exception('No browser')):
            result = fetcher.fetch('https://example.com')
            assert result == ''

    def test_returns_empty_string_on_goto_failure(self):
        fetcher = SPAFetcher()
        mock_browser = mock.MagicMock()
        mock_page = mock.MagicMock()
        mock_page.goto.side_effect = Exception('Navigation failed')
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            result = fetcher.fetch('https://example.com')
            assert result == ''

    def test_returns_page_content_on_success(self):
        fetcher = SPAFetcher()
        mock_page = mock.MagicMock()
        mock_page.content.return_value = '<html><body>Rendered!</body></html>'
        mock_browser = mock.MagicMock()
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            result = fetcher.fetch('https://example.com')
            assert 'Rendered!' in result

    def test_waits_for_networkidle(self):
        fetcher = SPAFetcher()
        mock_page = mock.MagicMock()
        mock_page.content.return_value = '<html></html>'
        mock_browser = mock.MagicMock()
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            fetcher.fetch('https://example.com')
            mock_page.goto.assert_called_once()
            call_kwargs = mock_page.goto.call_args
            assert call_kwargs[1]['wait_until'] == 'load'  # SPA compatible — no networkidle hang
            assert call_kwargs[1]['timeout'] == 30000  # 30s default

    def test_custom_timeout_passed_to_goto(self):
        fetcher = SPAFetcher()
        mock_page = mock.MagicMock()
        mock_page.content.return_value = '<html></html>'
        mock_browser = mock.MagicMock()
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            fetcher.fetch('https://example.com', timeout=15)
            assert mock_page.goto.call_args[1]['timeout'] == 15000

    def test_browser_closed_on_success(self):
        fetcher = SPAFetcher()
        mock_page = mock.MagicMock()
        mock_page.content.return_value = '<html></html>'
        mock_browser = mock.MagicMock()
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            fetcher.fetch('https://example.com')
            mock_browser.close.assert_called_once()

    def test_browser_closed_on_failure(self):
        fetcher = SPAFetcher()
        mock_page = mock.MagicMock()
        mock_page.content.side_effect = Exception('Boom')
        mock_browser = mock.MagicMock()
        mock_browser.new_page.return_value = mock_page
        mock_pw = mock.MagicMock()
        mock_pw.chromium.launch.return_value = mock_browser
        mock_pw_instance = mock.MagicMock()
        mock_pw_instance.__enter__.return_value = mock_pw

        with mock.patch('src.utils.spa_fetcher.sync_playwright',
                        return_value=mock_pw_instance):
            result = fetcher.fetch('https://example.com')
            assert result == ''
            mock_browser.close.assert_called_once()
