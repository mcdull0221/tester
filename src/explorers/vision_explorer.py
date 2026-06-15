"""VL-driven exploration engine - the eyes and brain of the explorer."""
from __future__ import annotations
import json
import os
from typing import Optional
from loguru import logger


class VisionExplorer:
    """Explore pages using VL model as the primary understanding layer."""

    def __init__(self, vl_api_key: str = "", vl_model: str = "doubao-seed-2.0-pro",
                 vl_base_url: str = "", headless: bool = True):
        self._api_key = vl_api_key or os.getenv("MIDSCENE_MODEL_API_KEY", "")
        self._model = vl_model or os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")
        self._base_url = vl_base_url or os.getenv("MIDSCENE_MODEL_BASE_URL", "https://ark.cn-beijing.volces.com/api/coding/v3")
        self._headless = headless

    def calculate_depth_score(self, element_count: int, has_form: bool = False,
                              has_modal: bool = False) -> float:
        score = min(element_count / 20, 0.5)
        if has_form:
            score += 0.2
        if has_modal:
            score += 0.2
        return min(score, 1.0)

    def should_continue(self, depth: int, max_depth: int, pages_visited: int, max_pages: int) -> bool:
        if depth >= max_depth:
            return False
        if pages_visited >= max_pages:
            return False
        return True

    def build_analysis_prompt(self, url: str, completed_actions: list[dict]) -> str:
        actions_desc = json.dumps(completed_actions[-5:], ensure_ascii=False) if completed_actions else "无"
        return f"""你是一个专业的测试工程师，正在分析一个Web页面的截图。

页面URL: {url}
已完成操作: {actions_desc}

请仔细观察截图，输出JSON格式的分析结果（不要添加其他文字）：
```json
{{
  "page_type": "list|form|detail|modal|dashboard",
  "page_title": "页面标题",
  "visible_elements": [
    {{"type": "button|input|select|table|link", "text": "元素文字", "position": "位置描述"}}
  ],
  "navigation_links": [
    {{"text": "链接文字", "type": "sidebar_menu|button|tab"}}
  ],
  "anomalies": ["发现的异常"],
  "suggested_actions": [
    {{"action": "click|fill|select", "target": "目标", "value": "值(如适用)", "reason": "理由"}}
  ],
  "page_summary": "页面功能一句话描述"
}}
```"""

    def call_vl(self, screenshot_b64: str, prompt: str) -> Optional[dict]:
        if not self._api_key:
            logger.warning("[VisionExplorer] No VL API key")
            return None
        try:
            from urllib import request as url_request
            payload = {
                "model": self._model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}},
                        {"type": "text", "text": prompt}
                    ]
                }],
                "max_tokens": 2048,
                "temperature": 0.2,
            }
            req = url_request.Request(
                f"{self._base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._api_key}"},
                method="POST",
            )
            with url_request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                content = body["choices"][0]["message"]["content"]
                return self._parse_vl_response(content)
        except Exception as e:
            logger.error(f"[VisionExplorer] VL call failed: {e}")
            return None

    def _parse_vl_response(self, response: str) -> Optional[dict]:
        import re
        try:
            return json.loads(response)
        except:
            pass
        match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', response, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except:
                pass
        match = re.search(r'\{[\s\S]*\}', response)
        if match:
            try:
                return json.loads(match.group(0))
            except:
                pass
        return None
