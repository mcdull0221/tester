"""Tests for Stitch API client."""
import json
import pytest
import tempfile
import os
from unittest.mock import patch, MagicMock
from src.integrations.stitch_client import (
    fetch_screen, download_screenshot, download_html,
    fetch_screen_as_requirement,
)


class TestFetchScreen:
    @patch('src.integrations.stitch_client.url_request')
    def test_fetch_screen_success(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "screenshot": {"downloadUrl": "https://example.com/img.png"},
            "htmlCode": {"downloadUrl": "https://example.com/code.html"},
            "title": "Test Screen",
            "prompt": "Create a form page",
            "width": "1920", "height": "1080",
            "generatedBy": "HatterAgent", "screenType": "DESIGN",
        }).encode("utf-8")
        mock_req.urlopen.return_value = mock_resp
        mock_req.Request.return_value = MagicMock()

        result = fetch_screen("proj123", "scr456", api_key="test_key")
        assert result["title"] == "Test Screen"
        assert result["screenshot_url"] == "https://example.com/img.png"
        assert result["prompt"] == "Create a form page"

    def test_fetch_screen_no_api_key(self):
        with pytest.raises(ValueError, match="API key required"):
            fetch_screen("proj", "scr", api_key="")


class TestDownloadScreenshot:
    @patch('src.integrations.stitch_client.url_request')
    def test_download_screenshot(self, mock_req, tmp_path):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"fake_image_data"
        mock_req.urlopen.return_value = mock_resp
        mock_req.Request.return_value = MagicMock()

        path = str(tmp_path / "test.png")
        result = download_screenshot("https://example.com/img.png", path)
        assert os.path.exists(path)
        assert len(open(path, "rb").read()) == len(b"fake_image_data")


class TestFetchAsRequirement:
    @patch('src.integrations.stitch_client.fetch_screen')
    def test_fetch_as_requirement(self, mock_fetch, tmp_path):
        mock_fetch.return_value = {
            "screenshot_url": "",
            "html_url": "",
            "title": "新增网点管理页面",
            "prompt": "Create a network node form with 网点名称 and 所属代理商",
            "width": "2560", "height": "2048",
            "generated_by": "HatterAgent", "screen_type": "DESIGN",
        }

        result = fetch_screen_as_requirement("proj", "scr", api_key="key",
                                              save_dir=str(tmp_path))
        assert result["source"] == "stitch"
        assert result["title"] == "新增网点管理页面"
        assert "网点名称" in result["content"]
        assert "所属代理商" in result["content"]
