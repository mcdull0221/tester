"""Phase 0 - Self-Healing Engine

AI-driven element re-location when all POKB selectors fail.
DOM cleaning pipeline: 100KB raw HTML → 3KB semantic skeleton.
"""
from bs4 import BeautifulSoup, Comment
from loguru import logger


# ── DOM Cleaning Constants ────────────────────────────────

INTERACTIVE_TAGS = {'button', 'input', 'a', 'select', 'textarea', 'form', 'label'}

KEEP_ATTRS = {
    'id', 'class', 'name', 'type', 'placeholder', 'role',
    'aria-label', 'aria-expanded', 'aria-selected', 'aria-disabled',
    'href', 'alt', 'value', 'for', 'title',
}

# data-* attributes are kept if they start with these
KEEP_DATA_PREFIXES = ('data-testid', 'data-name', 'data-id', 'data-key',
                      'data-action', 'data-cy', 'data-state', 'data-value')

NOISE_TAGS = {'script', 'style', 'svg', 'link', 'meta', 'noscript', 'path',
              'head', 'iframe', 'canvas'}

MAX_DOM_TOKENS = 3000       # Max tokens for LLM input
MAX_DOM_CHARS = MAX_DOM_TOKENS * 4  # Rough: 1 token ≈ 4 chars
MAX_TEXT_LEN = 200           # Max text content length per node
MAX_DOM_DEPTH = 8            # Max nesting depth


class SelfHealingEngine:
    """
    AI 自愈引擎 — 仅在选择器全部失效时介入。

    DOM 脱水管线: page.content() (50-200KB) → _clean_dom_for_llm() (3-5KB)

    自愈策略 (按优先级):
    1. 文本模糊匹配 (无LLM)
    2. DOM锚点模糊比对 (无LLM)
    3. 角色+类型推断 (无LLM)
    4. LLM推理 (最后手段, 仅此一次AI调用)
    """

    def heal(self, page, failed_element: str,
             dom_snapshot: str, anchor_html: str,
             step_context: str) -> str | None:
        """
        Attempt to re-locate a failed element. Returns a new CSS selector or None.

        Parameters:
        - page: Playwright Page object
        - failed_element: element name from POKB (e.g. "登录按钮")
        - dom_snapshot: raw page.content()
        - anchor_html: historical DOM anchor from POKB
        - step_context: original step action text
        """
        logger.debug(f"  [自愈] 尝试定位: '{failed_element}'")

        # Strategy 1: Text fuzzy match (no LLM)
        result = self._text_fuzzy_match(page, failed_element)
        if result:
            logger.info(f"  [自愈] ✓ 策略1(文本匹配): {result}")
            return result

        # Strategy 2: DOM anchor fuzzy match (no LLM)
        if anchor_html:
            result = self._anchor_fuzzy_match(page, anchor_html)
            if result:
                logger.info(f"  [自愈] ✓ 策略2(锚点匹配): {result}")
                return result

        # Strategy 3: Role + type inference (no LLM)
        result = self._role_inference(page, failed_element, step_context)
        if result:
            logger.info(f"  [自愈] ✓ 策略3(角色推断): {result}")
            return result

        # Strategy 4: LLM reasoning (last resort)
        logger.info(f"  [自愈] 策略1-3均失败，启动LLM推理...")
        cleaned_dom = self._clean_dom_for_llm(dom_snapshot, failed_element)

        result = self._llm_locate(
            dom_fragment=cleaned_dom,
            element_description=failed_element,
            anchor_reference=anchor_html,
            step_context=step_context,
            page=page,
        )

        if result:
            logger.info(f"  [自愈] ✓ 策略4(LLM推理): {result}")
        else:
            logger.error(f"  [自愈] ✗ 全部策略失败: '{failed_element}'")

        return result

    # ── DOM Cleaning Pipeline ────────────────────────────

    def _clean_dom_for_llm(self, raw_html: str, target_element: str) -> str:
        """
        DOM 脱水管线: 100KB → 3KB

        Steps:
        1. Remove noise tags (script/style/svg/...)
        2. Remove comments
        3. Keep only interactive tags + semantically-attributed containers
        4. Strip decorative attributes (keep id/class/data-*/aria-*/role/...)
        5. Truncate long text (>200 chars)
        6. Token budget control (≤ MAX_DOM_TOKENS)
        """
        soup = BeautifulSoup(raw_html, 'html.parser')

        # 1. Remove noise tags
        for tag_name in NOISE_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        # 2. Remove comments
        for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
            comment.extract()

        # 3. Keep interactive tags + containers with semantic attributes
        for el in soup.find_all():
            if el.name not in INTERACTIVE_TAGS:
                has_key_attr = any(
                    attr in str(el.attrs)
                    for attr in ['id=', 'class=', 'data-', 'aria-', 'role=']
                )
                if not has_key_attr:
                    # Replace with text content
                    if el.string and el.string.strip():
                        text = el.string.strip()[:100]
                        el.replace_with(f'[{text}]')
                    else:
                        el.unwrap()

        # 4. Strip decorative attributes
        for el in soup.find_all():
            attrs_to_remove = []
            for attr_name in el.attrs:
                keep = (
                    attr_name in KEEP_ATTRS or
                    any(attr_name.startswith(prefix.replace('*', ''))
                        for prefix in KEEP_DATA_PREFIXES)
                )
                if not keep:
                    attrs_to_remove.append(attr_name)
            for attr in attrs_to_remove:
                del el[attr]

        # 5. Truncate long text
        for el in soup.find_all(string=True):
            s = el.string or ''
            if len(s) > MAX_TEXT_LEN:
                el.string = s[:MAX_TEXT_LEN] + '...'

        # 6. Token budget control
        result = str(soup)
        if len(result) > MAX_DOM_CHARS:
            result = self._crop_to_relevant(soup, target_element)

        logger.debug(f"  [DOM清洗] {len(raw_html)} → {len(result)} chars "
                    f"({len(result)/max(len(raw_html),1)*100:.1f}%)")

        return result

    def _crop_to_relevant(self, soup: BeautifulSoup, target: str) -> str:
        """Crop DOM to subtrees containing the target element keywords."""
        # Find the most relevant subtree
        keywords = target.replace('按钮', '').replace('输入框', '').strip()

        for el in soup.find_all():
            text = (el.get_text() or '').strip()
            if keywords and keywords in text:
                # Keep only this subtree
                return str(el)[:MAX_DOM_CHARS]

        # Fallback: return first N chars
        return str(soup)[:MAX_DOM_CHARS]

    # ── Self-Healing Strategies ──────────────────────────

    def _text_fuzzy_match(self, page, element_name: str) -> str | None:
        """Strategy 1: Find element by text content similarity."""
        clean = element_name.replace('按钮', '').replace('输入框', '').replace('选择器', '').strip()

        candidates = [
            f'button:has-text("{clean}")',
            f'a:has-text("{clean}")',
            f'[placeholder*="{clean}"]',
            f'[aria-label*="{clean}"]',
            f'text="{clean}"',
        ]

        for css in candidates:
            try:
                loc = page.locator(css).first
                if loc.is_visible(timeout=2000):
                    return css
            except Exception:
                continue

        return None

    def _anchor_fuzzy_match(self, page, anchor_html: str) -> str | None:
        """Strategy 2: Match against historical DOM anchor."""
        if not anchor_html:
            return None

        # Extract key attributes from anchor
        soup = BeautifulSoup(anchor_html, 'html.parser')
        el = soup.find()  # First element
        if not el:
            return None

        # Try data-testid first (most stable)
        testid = el.get('data-testid')
        if testid:
            try:
                css = f'[data-testid="{testid}"]'
                if page.locator(css).first.is_visible(timeout=2000):
                    return css
            except Exception:
                pass

        # Try id
        el_id = el.get('id')
        if el_id:
            try:
                css = f'#{el_id}'
                if page.locator(css).first.is_visible(timeout=2000):
                    return css
            except Exception:
                pass

        # Try name
        el_name = el.get('name')
        tag = el.name or 'input'
        if el_name:
            try:
                css = f'{tag}[name="{el_name}"]'
                if page.locator(css).first.is_visible(timeout=2000):
                    return css
            except Exception:
                pass

        return None

    def _role_inference(self, page, element_name: str, step_context: str) -> str | None:
        """Strategy 3: Infer element by role/type from context."""
        action = step_context.lower()

        # If the step is about input
        if any(w in action for w in ['输入', '填写', '填入']):
            # Try finding the nearest input before a button
            try:
                inputs = page.locator('input:visible').all()
                if inputs:
                    return 'input:visible'  # First visible input
            except Exception:
                pass

        # If the step is about clicking a button
        if any(w in action for w in ['点击', '提交', '确认', '登录']):
            try:
                buttons = page.locator('button:visible').all()
                if buttons:
                    # Prefer the last visible button (usually submit)
                    return 'button:visible:last-of-type'
            except Exception:
                pass

        # Try aria role
        role_map = {
            '按钮': 'button',
            '链接': 'link',
            '输入': 'textbox',
            '选择': 'combobox',
        }
        clean = element_name.replace('按钮', '').replace('输入框', '').strip()
        for cn_word, role in role_map.items():
            if cn_word in element_name:
                try:
                    css = f'[role="{role}"]:visible'
                    if page.locator(css).first.is_visible(timeout=2000):
                        return css
                except Exception:
                    continue

        return None

    def _llm_locate(self, dom_fragment: str, element_description: str,
                    anchor_reference: str, step_context: str,
                    page) -> str | None:
        """
        Strategy 4: LLM-based element location (last resort).

        Phase 3: Uses the unified LLMClient to call a real LLM (Anthropic/OpenAI)
        when API keys are available. Falls back to heuristic candidates otherwise.
        """
        logger.info(f"  [LLM推理] 输入DOM: {len(dom_fragment)} chars")
        logger.info(f"  [LLM推理] 目标元素: '{element_description}'")
        logger.info(f"  [LLM推理] 步骤上下文: '{step_context[:100]}'")

        # ── Try real LLM first ──────────────────────────
        try:
            from src.ai.llm_client import create_llm_client
            from src.utils.config import get_llm_config

            llm_config = get_llm_config()
            client = create_llm_client(provider=llm_config.get("provider", "auto"))

            prompt = (
                f"DOM fragment:\n{dom_fragment}\n\n"
                f"Target element: {element_description}\n"
                f"Step context: {step_context}\n"
                f"Historical anchor: {anchor_reference or 'none'}\n\n"
                f"Return ONLY one valid CSS selector to locate the target element. No explanation."
            )
            css = client.chat(
                system="Return a CSS selector locating the target interactive element. Only the selector, nothing else.",
                user=prompt,
                temperature=0.1,
                max_tokens=200,
            )

            # Clean response and validate
            css = css.strip().strip('`').strip('"').strip("'").strip()
            if css:
                try:
                    loc = page.locator(css).first
                    if loc.is_visible(timeout=3000):
                        logger.info(f"  [LLM推理] 真实LLM找到元素: {css}")
                        return css
                except Exception:
                    logger.debug(f"  [LLM推理] LLM selector '{css}' invalid on page")
        except Exception as e:
            logger.debug(f"  [LLM推理] Real LLM unavailable: {e}")

        # ── Fallback: heuristic candidates ──────────────
        clean = element_description.replace('按钮', '').replace('输入框', '').strip()

        aggressive_candidates = [
            f'[aria-label*="{clean}" i]',
            f'[title*="{clean}" i]',
            f'button:has-text("{clean}")',
            f'input[placeholder*="{clean}" i]',
            f'[role="button"]:has-text("{clean}")',
            f'label:has-text("{clean}") + input',
            f'.btn:has-text("{clean}")',
            f'button[type="submit"]',
        ]

        for css in aggressive_candidates:
            try:
                loc = page.locator(css).first
                if loc.is_visible(timeout=1500):
                    logger.info(f"  [LLM仿真] 找到元素: {css}")
                    return css
            except Exception:
                continue

        return None
