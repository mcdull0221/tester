"""Shared step screenshot capture utility.

Provides JavaScript-based element highlighting and screenshot capture
for both WebTestRunner and MidsceneRunner.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page
from loguru import logger


def capture_step_screenshot(
    page: Page,
    selector: str,
    step_num: int,
    action_type: str,
    element_name: str,
    case_id: str,
    screenshot_dir: Path,
):
    """Capture a screenshot with the target element highlighted by CSS selector.

    Adds a red border + label overlay via JavaScript, takes a screenshot,
    then removes the overlay.
    """
    try:
        # Add highlight overlay via JavaScript
        page.evaluate("""(args) => {
            const selector = args[0];
            const stepNum = args[1];

            // Remove any previous highlight
            const old = document.getElementById('__test_highlight__');
            if (old) old.remove();

            const el = document.querySelector(selector);
            if (!el) return;

            const rect = el.getBoundingClientRect();

            // Create highlight border
            const overlay = document.createElement('div');
            overlay.id = '__test_highlight__';
            overlay.style.cssText = [
                'position: fixed',
                `left: ${rect.left - 3}px`,
                `top: ${rect.top - 3}px`,
                `width: ${rect.width + 6}px`,
                `height: ${rect.height + 6}px`,
                'border: 3px solid #ff4444',
                'background: rgba(255, 68, 68, 0.15)',
                'z-index: 999999',
                'pointer-events: none',
                'box-shadow: 0 0 12px rgba(255, 68, 68, 0.6)',
                'border-radius: 4px',
            ].join(';');

            // Create label
            const label = document.createElement('div');
            label.style.cssText = [
                'position: fixed',
                `left: ${rect.left - 3}px`,
                `top: ${rect.top - 28}px`,
                'background: #ff4444',
                'color: white',
                'font-size: 12px',
                'font-weight: bold',
                'padding: 2px 8px',
                'border-radius: 3px',
                'z-index: 999999',
                'pointer-events: none',
                'white-space: nowrap',
                'font-family: sans-serif',
            ].join(';');
            label.textContent = 'STEP ' + stepNum;

            overlay.appendChild(label);
            document.body.appendChild(overlay);
        }""", [selector, step_num])

        _take_and_save(page, step_num, action_type, element_name,
                       case_id, screenshot_dir)

    except Exception as e:
        logger.debug(f"    Step screenshot failed: {e}")
    finally:
        _remove_highlight(page)


def capture_step_screenshot_coord(
    page: Page,
    coords: dict,
    step_num: int,
    action_type: str,
    element_name: str,
    case_id: str,
    screenshot_dir: Path,
):
    """Capture screenshot with a red crosshair at the given coordinates.

    Used for coordinate-based element location (VL model results).
    """
    try:
        cx, cy = int(coords['x']), int(coords['y'])

        page.evaluate("""(args) => {
            const cx = args[0], cy = args[1], stepNum = args[2];

            // Remove previous
            const old = document.getElementById('__test_highlight__');
            if (old) old.remove();

            // Crosshair circle
            const overlay = document.createElement('div');
            overlay.id = '__test_highlight__';
            overlay.style.cssText = [
                'position: fixed',
                `left: ${cx - 25}px`,
                `top: ${cy - 25}px`,
                'width: 50px',
                'height: 50px',
                'border: 3px solid #ff4444',
                'background: rgba(255, 68, 68, 0.2)',
                'z-index: 999999',
                'pointer-events: none',
                'box-shadow: 0 0 12px rgba(255, 68, 68, 0.6)',
                'border-radius: 50%',
            ].join(';');

            // Horizontal line
            const hLine = document.createElement('div');
            hLine.className = '__test_hl__';
            hLine.style.cssText = [
                'position: fixed',
                `left: ${cx - 20}px`,
                `top: ${cy}px`,
                'width: 40px',
                'height: 2px',
                'background: #ff4444',
                'z-index: 999999',
                'pointer-events: none',
            ].join(';');

            // Vertical line
            const vLine = document.createElement('div');
            vLine.className = '__test_hl__';
            vLine.style.cssText = [
                'position: fixed',
                `left: ${cx}px`,
                `top: ${cy - 20}px`,
                'width: 2px',
                'height: 40px',
                'background: #ff4444',
                'z-index: 999999',
                'pointer-events: none',
            ].join(';');

            // Label
            const label = document.createElement('div');
            label.className = '__test_hl__';
            label.style.cssText = [
                'position: fixed',
                `left: ${cx + 30}px`,
                `top: ${cy - 12}px`,
                'background: #ff4444',
                'color: white',
                'font-size: 12px',
                'font-weight: bold',
                'padding: 2px 8px',
                'border-radius: 3px',
                'z-index: 999999',
                'pointer-events: none',
                'white-space: nowrap',
                'font-family: sans-serif',
            ].join(';');
            label.textContent = 'STEP ' + stepNum + ' (' + cx + ', ' + cy + ')';

            document.body.appendChild(overlay);
            document.body.appendChild(hLine);
            document.body.appendChild(vLine);
            document.body.appendChild(label);
        }""", [cx, cy, step_num])

        _take_and_save(page, step_num, action_type, element_name,
                       case_id, screenshot_dir)

    except Exception as e:
        logger.debug(f"    Step screenshot failed: {e}")
    finally:
        _remove_highlight(page)


def _take_and_save(
    page: Page,
    step_num: int,
    action_type: str,
    element_name: str,
    case_id: str,
    screenshot_dir: Path,
):
    """Take screenshot and save to disk."""
    ts = datetime.now().strftime('%H%M%S')
    safe = (element_name
            .replace('"', '')
            .replace("'", '')
            .replace(' ', '_'))[:20]
    filename = f"{case_id}_step{step_num}_{action_type}_{safe}_{ts}.png"
    filepath = screenshot_dir / filename
    page.screenshot(path=str(filepath), full_page=False)
    logger.info(f"    Step screenshot: {filename}")


def _remove_highlight(page: Page):
    """Remove all highlight overlays injected by the screenshot capture."""
    try:
        page.evaluate("""() => {
            const el = document.getElementById('__test_highlight__');
            if (el) el.remove();
            document.querySelectorAll('.__test_hl__').forEach(e => e.remove());
        }""")
    except Exception:
        pass
