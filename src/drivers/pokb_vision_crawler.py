"""POKB Vision Crawler — Phase 4 (Plan E).

Uses Midscene-style visual AI to automatically discover interactive elements
on a page, extract their coordinates, reverse-lookup CSS selectors, and
register them into the Page Object Knowledge Base.

Key use cases:
- Canvas-rendered pages (no DOM tree to parse)
- Cross-origin iframe contents
- Custom UI components (Element Plus, Ant Design, etc.)
- Shadow DOM elements
- Initial POKB population for a new application

Flow:
  1. Open page via Playwright
  2. Take screenshot
  3. Send to VL model: "list all interactive elements with positions"
  4. Parse response → element names + coordinates
  5. Reverse-lookup CSS selectors via document.elementFromPoint
  6. batch_insert into POKB
"""

from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from urllib import request, error as urllib_error

from playwright.sync_api import sync_playwright, Page, Browser
from loguru import logger

from src.drivers.pokb import PageObjectKB


class VisionCrawler:
    """Use visual AI to discover page elements and register them in POKB."""

    def __init__(self, midscene_config: dict, *,
                 headless: bool = True,
                 viewport_width: int = 1920,
                 viewport_height: int = 1080,
                 browser_type: str = "chromium",
                 base_url: str = "http://localhost:8501/",
                 pokb_path: str = "data/pokb.db",
                 login_manager=None):
        mc = midscene_config or {}
        self._vl_model = mc.get('model_name', 'qwen3.5-plus')
        self._vl_base_url = mc.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
        self._vl_api_key = mc.get('api_key', '')
        self._vl_temperature = mc.get('temperature', 0.1)
        self._vl_timeout = mc.get('timeout_ms', 30000) / 1000.0
        self._vl_enabled = mc.get('enabled', False)

        self._headless = headless
        self._viewport = {'width': viewport_width, 'height': viewport_height}
        self._browser_type = browser_type
        self._base_url = base_url
        self._pokb_path = pokb_path
        self._login_manager = login_manager

    # ── Main API ─────────────────────────────────────────────────

    def crawl_page(self, page_url: str, page_name: str = "") -> list[str]:
        """Crawl a single page: discover elements → register in POKB.

        Args:
            page_url: Full URL or relative path to crawl.
            page_name: Human-readable page name. Auto-inferred if empty.

        Returns:
            List of generated po_ids registered in POKB.
        """
        logger.info(f"👁️ VisionCrawler: 开始爬取 {page_url}")

        # Resolve URL
        full_url = page_url
        if not full_url.startswith(('http://', 'https://')):
            if self._base_url:
                base = self._base_url.rstrip('/')
                full_url = f"{base}{page_url}" if page_url.startswith('/') else f"{base}/{page_url}"
            elif page_url.startswith('/#/'):
                full_url = f"http://localhost:8501{page_url}"

        if not page_name:
            page_name = self._infer_page_name(full_url)

        pokb = PageObjectKB(self._pokb_path)

        with sync_playwright() as pw:
            browser = self._launch_browser(pw)
            try:
                auth_state = None
                if self._login_manager and self._login_manager.is_configured():
                    auth_state = self._login_manager.ensure_authenticated(browser)

                context_kwargs: dict = {"viewport": self._viewport}
                if auth_state:
                    context_kwargs["storage_state"] = auth_state
                context = browser.new_context(**context_kwargs)
                page = context.new_page()

                # Navigate
                logger.debug(f"  导航到: {full_url}")
                page.goto(full_url, wait_until='load', timeout=30000)
                page.wait_for_timeout(2000)

                # Detect actual page key for POKB storage
                page_key = self._page_key(page.url, page)

                # Step 1: Discover elements via VL model
                elements = self._discover_elements(page)
                if not elements:
                    logger.warning(f"  视觉模型未发现任何元素")
                    return []

                logger.info(f"  发现 {len(elements)} 个可交互元素")

                # Step 2: Reverse-lookup CSS selectors
                entries = []
                for elem in elements:
                    try:
                        selector = self._reverse_lookup_selector(page, elem)
                        if selector:
                            entries.append({
                                'page_url': page_key,
                                'page_name': page_name,
                                'element_name': elem.get('name', '未命名元素'),
                                'element_type': elem.get('type', 'button'),
                                'primary_selector': selector,
                                'fallback_selectors': [],
                                'locator_strategy': 'visual_ai',
                                'source': 'vision_crawler',
                                'remark': f"视觉爬取: {elem.get('role', '')}",
                            })
                    except Exception as e:
                        logger.debug(f"    反向查找失败 '{elem.get('name', '?')}': {e}")

                # Step 3: Batch insert into POKB
                if entries:
                    po_ids = pokb.batch_insert(entries)
                    logger.info(f"  ✓ 注册 {len(po_ids)} 个页面对象到POKB")
                    return po_ids
                else:
                    logger.warning(f"  ✗ 未能注册任何元素")
                    return []

            finally:
                if browser:
                    try:
                        browser.close()
                    except Exception:
                        pass

    def crawl_flow(self, start_url: str, steps: list[str]) -> dict[str, list[str]]:
        """Crawl multiple pages by following a flow.

        Args:
            start_url: Initial page URL.
            steps: Natural language steps describing navigation actions
                   (e.g. ["点击设备管理", "点击新增设备"]).

        Returns:
            Dict mapping page_url → list of po_ids registered.
        """
        logger.info(f"👁️ VisionCrawler: 流程爬取 {start_url} ({len(steps)} 步)")

        results = {}
        with sync_playwright() as pw:
            browser = self._launch_browser(pw)
            try:
                auth_state = None
                if self._login_manager and self._login_manager.is_configured():
                    auth_state = self._login_manager.ensure_authenticated(browser)

                context_kwargs: dict = {"viewport": self._viewport}
                if auth_state:
                    context_kwargs["storage_state"] = auth_state
                context = browser.new_context(**context_kwargs)
                page = context.new_page()

                # Navigate to start
                page.goto(start_url, wait_until='load', timeout=30000)
                page.wait_for_timeout(2000)

                # Crawl start page
                page_key = self._page_key(page.url, page)
                page_name = self._infer_page_name(start_url)
                elements = self._discover_elements(page)
                if elements:
                    po_ids = self._register_elements(page, elements, page_key, page_name)
                    results[start_url] = po_ids

                # Execute each step
                for i, step_text in enumerate(steps):
                    logger.info(f"  步骤 {i+1}/{len(steps)}: {step_text}")
                    try:
                        self._execute_flow_step(page, step_text)
                        page.wait_for_timeout(2000)

                        page_key = self._page_key(page.url, page)
                        page_name = self._infer_page_name(page.url)
                        elements = self._discover_elements(page)
                        if elements:
                            po_ids = self._register_elements(page, elements, page_key, page_name)
                            results[page.url] = po_ids
                    except Exception as e:
                        logger.warning(f"    流程步骤失败: {e}")
                        break

            finally:
                if browser:
                    try:
                        browser.close()
                    except Exception:
                        pass

        total = sum(len(ids) for ids in results.values())
        logger.info(f"  流程完成: {len(results)} 页面, {total} 个元素")
        return results

    def refresh_expired(self, days: int = 7) -> int:
        """Refresh stale POKB entries by re-crawling their pages.

        Args:
            days: Number of days since last validation to consider stale.

        Returns:
            Number of entries refreshed.
        """
        pokb = PageObjectKB(self._pokb_path)
        expired = pokb.get_expired(days=days)
        if not expired:
            logger.info("  没有过期条目需要刷新")
            return 0

        logger.info(f"  刷新 {len(expired)} 条过期POKB条目 (>{days}天未验证)")

        # Group by page_url to minimize page loads
        pages: dict[str, list[dict]] = {}
        for entry in expired:
            url = entry.get('page_url', '')
            if url not in pages:
                pages[url] = []
            pages[url].append(entry)

        refreshed = 0
        for page_url, entries in pages.items():
            try:
                element_names = [e.get('element_name', '') for e in entries]
                self.crawl_page(page_url, entries[0].get('page_name', ''))
                pokb.mark_validated_batch(page_url, element_names)
                refreshed += len(entries)
            except Exception as e:
                logger.warning(f"    刷新失败 {page_url}: {e}")

        pokb.close()
        return refreshed

    # ── Vision AI core ───────────────────────────────────────────

    def _discover_elements(self, page: Page) -> list[dict]:
        """Take screenshot and ask VL model to list all interactive elements.

        Returns:
            List of dicts: [{name, type, role, x, y}, ...]
        """
        if not self._vl_api_key or not self._vl_enabled:
            logger.warning("  视觉模型未配置，使用DOM启发式扫描")
            return self._dom_heuristic_discover(page)

        try:
            screenshot_bytes = page.screenshot(type='png', full_page=False)
            screenshot_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')

            prompt = (
                "你是一个UI元素识别助手。请分析截图，列出页面中所有可交互的元素。\n\n"
                "请以JSON数组格式返回，每个元素包含以下字段:\n"
                "- name: 元素的描述名称（中文，如\"登录按钮\"、\"用户名输入框\"）\n"
                "- type: 元素类型，取值为 button/input/select/link/checkbox/tab/menu-item/icon\n"
                "- role: 元素的功能角色（如\"导航\"、\"表单\"、\"操作\"）\n"
                "- x: 元素中心点的X坐标（像素）\n"
                "- y: 元素中心点的Y坐标（像素）\n\n"
                "请识别并返回所有可见的按钮、输入框、下拉框、链接、复选框、标签页等。\n"
                "格式示例:\n"
                '[{"name":"登录按钮","type":"button","role":"操作","x":960,"y":540}, ...]\n\n'
                "只返回JSON数组，不要其他内容。"
            )

            response = self._call_vl_model(screenshot_b64, prompt)
            if not response:
                return self._dom_heuristic_discover(page)

            return self._parse_elements_json(response)
        except Exception as e:
            logger.warning(f"  视觉发现失败，回退到DOM扫描: {e}")
            return self._dom_heuristic_discover(page)

    def _dom_heuristic_discover(self, page: Page) -> list[dict]:
        """Fallback: discover elements via DOM heuristics (no VL model needed).

        Scans for common interactive elements: buttons, inputs, selects, links,
        and elements with ARIA roles.
        """
        elements = page.evaluate("""() => {
            const results = [];
            const seen = new Set();

            const selectors = [
                'button:visible', 'a:visible', 'input:visible',
                'select:visible', 'textarea:visible',
                '[role="button"]:visible', '[role="tab"]:visible',
                '[role="menuitem"]:visible', '[role="checkbox"]:visible',
                '[role="combobox"]:visible', '[role="textbox"]:visible',
                '[role="link"]:visible', '[onclick]:visible',
                'label:visible', '[data-testid]:visible',
            ];

            selectors.forEach(sel => {
                try {
                    document.querySelectorAll(sel).forEach(el => {
                        const rect = el.getBoundingClientRect();
                        if (rect.width === 0 || rect.height === 0) return;
                        if (rect.bottom < 0 || rect.top > window.innerHeight) return;

                        const text = (el.textContent || '').trim().slice(0, 40)
                            || (el.getAttribute('aria-label') || '')
                            || (el.getAttribute('placeholder') || '')
                            || (el.getAttribute('title') || '')
                            || (el.getAttribute('data-testid') || '')
                            || (el.name || '')
                            || (el.id || '');

                        if (!text || seen.has(text)) return;
                        seen.add(text);

                        let type = 'button';
                        const tag = el.tagName.toLowerCase();
                        if (tag === 'input') {
                            const inputType = (el.type || 'text').toLowerCase();
                            type = inputType === 'checkbox' ? 'checkbox' : 'input';
                        } else if (tag === 'select') type = 'select';
                        else if (tag === 'a') type = 'link';
                        else if (tag === 'textarea') type = 'input';

                        results.push({
                            name: text,
                            type: type,
                            role: tag,
                            x: Math.round(rect.left + rect.width / 2),
                            y: Math.round(rect.top + rect.height / 2),
                        });
                    });
                } catch(e) {}
            });

            return results.slice(0, 50);
        }""")

        logger.info(f"  DOM启发式发现 {len(elements)} 个元素")
        return elements

    def _call_vl_model(self, screenshot_b64: str, prompt: str) -> str | None:
        """Send screenshot + prompt to VL model."""
        try:
            url = f"{self._vl_base_url.rstrip('/')}/chat/completions"
            payload = json.dumps({
                "model": self._vl_model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{screenshot_b64}",
                                "detail": "high",
                            }
                        },
                        {"type": "text", "text": prompt},
                    ]
                }],
                "max_tokens": 4096,
                "temperature": self._vl_temperature,
            }).encode("utf-8")

            req = request.Request(url, data=payload, method="POST")
            req.add_header("Content-Type", "application/json")
            req.add_header("Authorization", f"Bearer {self._vl_api_key}")
            req.add_header("Accept", "application/json")

            logger.debug(f"    → VL API: {len(screenshot_b64)} chars b64, {len(prompt)} chars prompt")
            resp = request.urlopen(req, timeout=self._vl_timeout)
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("choices", [{}])[0].get("message", {}).get("content", "")
        except urllib_error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            logger.error(f"    VL API HTTP {e.code}: {err_body[:300]}")
            return None
        except Exception as e:
            logger.error(f"    VL API 失败: {e}")
            return None

    def _parse_elements_json(self, text: str) -> list[dict]:
        """Parse VL model response into element list."""
        if not text:
            return []

        # Extract JSON array from response
        text = text.strip()

        # Try array in code block
        m = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
        if m:
            text = m.group(1).strip()

        # Try direct array
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [e for e in data if isinstance(e, dict) and 'name' in e]
        except json.JSONDecodeError:
            pass

        # Try to find JSON array
        m = re.search(r'\[.*\]', text, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group())
                if isinstance(data, list):
                    return [e for e in data if isinstance(e, dict) and 'name' in e]
            except json.JSONDecodeError:
                pass

        logger.warning(f"    无法解析元素列表: {text[:200]}")
        return []

    # ── DOM reverse lookup ───────────────────────────────────────

    def _reverse_lookup_selector(self, page: Page, element: dict) -> str | None:
        """Given pixel coordinates, find the best CSS selector for the element."""
        x, y = element.get('x', 0), element.get('y', 0)

        result = page.evaluate(f"""([x, y]) => {{
            const el = document.elementFromPoint(x, y);
            if (!el || el === document.body || el === document.documentElement) return null;

            const tag = el.tagName.toLowerCase();

            // Priority: id > data-testid > aria-label > name > class
            if (el.id) return '#' + CSS.escape(el.id);

            const testId = el.getAttribute('data-testid');
            if (testId) return '[data-testid="' + testId + '"]';

            const ariaLabel = el.getAttribute('aria-label');
            if (ariaLabel) return '[aria-label="' + ariaLabel + '"]';

            if (el.name) return '[name="' + el.name + '"]';

            // Build from role + text
            const role = el.getAttribute('role') || '';
            const text = (el.textContent || '').trim().slice(0, 30);
            if (role && text) return '[role="' + role + '"]' + ':has-text("' + text + '")';

            // Class-based
            const cls = el.className;
            if (cls && typeof cls === 'string') {{
                const parts = cls.trim().split(/\\s+/).filter(c => c.length > 0 && c.length < 30).slice(0, 2);
                if (parts.length > 0) return tag + '.' + parts.join('.');
            }}

            // Text-based for buttons/links
            if ((tag === 'button' || tag === 'a') && text) {{
                return tag + ':has-text("' + text + '")';
            }}

            // Placeholder for inputs
            if (tag === 'input') {{
                const ph = el.getAttribute('placeholder') || el.getAttribute('aria-placeholder');
                if (ph) return 'input[placeholder*="' + ph.slice(0, 20) + '"]';
            }}

            return null;
        }}""", [x, y])

        if result and len(result) < 200:
            return result

        logger.debug(f"    反向查找返回空或过长: {result}")
        return None

    def _register_elements(self, page: Page, elements: list[dict],
                           page_key: str, page_name: str) -> list[str]:
        """Register discovered elements in POKB."""
        pokb = PageObjectKB(self._pokb_path)
        entries = []
        for elem in elements:
            try:
                selector = self._reverse_lookup_selector(page, elem)
                if not selector:
                    continue
                entries.append({
                    'page_url': page_key,
                    'page_name': page_name,
                    'element_name': elem.get('name', '未命名元素'),
                    'element_type': elem.get('type', 'button'),
                    'primary_selector': selector,
                    'fallback_selectors': [],
                    'locator_strategy': 'visual_ai',
                    'source': 'vision_crawler',
                    'remark': f"视觉爬取: {elem.get('role', '')}",
                })
            except Exception as e:
                logger.debug(f"    注册失败 '{elem.get('name', '?')}': {e}")

        if entries:
            po_ids = pokb.batch_insert(entries)
            pokb.close()
            return po_ids

        pokb.close()
        return []

    # ── Flow execution ───────────────────────────────────────────

    def _execute_flow_step(self, page: Page, step_text: str):
        """Execute a single flow step using visual AI to locate and click."""
        # Try VL model first
        if self._vl_api_key and self._vl_enabled:
            try:
                screenshot_bytes = page.screenshot(type='png', full_page=False)
                screenshot_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')

                prompt = (
                    f"请在截图中找到以下元素并返回其中心坐标:\n"
                    f"元素描述: {step_text}\n"
                    f"操作: 点击\n\n"
                    f'返回JSON: {{"x": <int>, "y": <int>, "found": true}}'
                )

                response = self._call_vl_model(screenshot_b64, prompt)
                if response:
                    coords = self._parse_coords(response)
                    if coords:
                        page.mouse.click(coords['x'], coords['y'])
                        return
            except Exception as e:
                logger.debug(f"    VL定位失败: {e}")

        # Fallback: try text-based click
        try:
            page.locator(f'button:has-text("{step_text}")').first.click(timeout=3000)
            return
        except Exception:
            pass

        try:
            page.locator(f'a:has-text("{step_text}")').first.click(timeout=3000)
            return
        except Exception:
            pass

        raise RuntimeError(f"无法执行步骤: {step_text}")

    def _parse_coords(self, text: str) -> dict | None:
        """Parse coordinates from VL response."""
        try:
            data = json.loads(text)
            if isinstance(data, dict) and data.get('found', True):
                return {'x': int(data['x']), 'y': int(data['y'])}
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            pass

        m = re.search(r'[\(\[]?\s*(\d+)\s*[,，]\s*(\d+)\s*[\)\]]?', text)
        if m:
            return {'x': int(m.group(1)), 'y': int(m.group(2))}
        return None

    # ── Helpers ──────────────────────────────────────────────────

    def _launch_browser(self, pw) -> Browser:
        if self._browser_type == "edge":
            return pw.chromium.launch(channel="msedge", headless=self._headless)
        launcher = getattr(pw, self._browser_type, pw.chromium)
        return launcher.launch(headless=self._headless)

    @staticmethod
    def _page_key(url: str, page: Page | None = None) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._page_key(url, page)

    @staticmethod
    def _infer_page_name(url: str) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._infer_page_name(url)
