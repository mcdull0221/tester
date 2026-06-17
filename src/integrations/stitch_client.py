"""Stitch API client — fetch design screens from Stitch projects."""
from __future__ import annotations
import json
import os
from pathlib import Path
from loguru import logger

try:
    from urllib import request as url_request
except ImportError:
    import urllib.request as url_request


STITCH_API_BASE = "https://stitch.googleapis.com/v1"
DEFAULT_API_KEY = os.getenv("STITCH_API_KEY", "")


def fetch_screen(project_id: str, screen_id: str, api_key: str = "") -> dict:
    """Fetch a single screen from Stitch.

    Args:
        project_id: Stitch project ID
        screen_id: Screen ID within the project
        api_key: Stitch API key

    Returns:
        dict with keys: screenshot_url, html_url, title, prompt, metadata
    """
    key = api_key or DEFAULT_API_KEY
    if not key:
        raise ValueError("Stitch API key required. Set STITCH_API_KEY env var or pass api_key.")

    url = f"{STITCH_API_BASE}/projects/{project_id}/screens/{screen_id}"
    req = url_request.Request(url, headers={
        "X-Goog-Api-Key": key,
        "Content-Type": "application/json",
    })

    try:
        resp = url_request.urlopen(req, timeout=15)
        data = json.loads(resp.read().decode("utf-8"))

        return {
            "screenshot_url": data.get("screenshot", {}).get("downloadUrl", ""),
            "html_url": data.get("htmlCode", {}).get("downloadUrl", ""),
            "title": data.get("title", ""),
            "prompt": data.get("prompt", ""),
            "width": data.get("width", ""),
            "height": data.get("height", ""),
            "generated_by": data.get("generatedBy", ""),
            "screen_type": data.get("screenType", ""),
        }
    except Exception as e:
        logger.error(f"[StitchAPI] Fetch failed: {e}")
        raise


def download_screenshot(screenshot_url: str, save_path: str) -> str:
    """Download screenshot from Stitch URL."""
    req = url_request.Request(screenshot_url)
    resp = url_request.urlopen(req, timeout=30)
    data = resp.read()

    path = Path(save_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)

    logger.info(f"[StitchAPI] Screenshot saved: {path} ({len(data)} bytes)")
    return str(path)


def download_html(html_url: str, save_path: str) -> str:
    """Download HTML code from Stitch URL."""
    req = url_request.Request(html_url)
    resp = url_request.urlopen(req, timeout=30)
    data = resp.read().decode("utf-8")

    path = Path(save_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)

    logger.info(f"[StitchAPI] HTML saved: {path} ({len(data)} chars)")
    return str(path)


def fetch_screen_as_requirement(project_id: str, screen_id: str,
                                 api_key: str = "", save_dir: str = "data/stitch") -> dict:
    """Fetch a Stitch screen and return as a requirement for exploration.

    Downloads screenshot + HTML, returns structured requirement data.
    """
    screen = fetch_screen(project_id, screen_id, api_key)

    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    # Download screenshot
    screenshot_path = ""
    if screen["screenshot_url"]:
        screenshot_path = download_screenshot(
            screen["screenshot_url"],
            str(save_path / f"screen_{screen_id[:8]}.png")
        )

    # Download HTML
    html_path = ""
    html_content = ""
    if screen["html_url"]:
        html_path = download_html(
            screen["html_url"],
            str(save_path / f"screen_{screen_id[:8]}.html")
        )
        html_content = Path(html_path).read_text(encoding="utf-8")

    # Build requirement from prompt + HTML structure
    requirement_text = screen["prompt"]
    if html_content:
        # Extract key elements from HTML
        import re
        labels = re.findall(r'>([^<]{2,30})<', html_content)
        requirement_text += "\n\n页面元素:\n"
        for label in labels[:20]:
            label = label.strip()
            if label and not label.startswith('{') and not label.startswith('<'):
                requirement_text += f"- {label}\n"

    return {
        "source": "stitch",
        "project_id": project_id,
        "screen_id": screen_id,
        "title": screen["title"],
        "prompt": screen["prompt"],
        "screenshot_path": screenshot_path,
        "html_path": html_path,
        "content": requirement_text,
        "metadata": {
            "width": screen["width"],
            "height": screen["height"],
            "generated_by": screen["generated_by"],
            "screen_type": screen["screen_type"],
        },
    }
