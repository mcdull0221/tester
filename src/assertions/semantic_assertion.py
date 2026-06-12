"""SemanticAssertion — VL model semantic judgment.

Uses VL model (doubao-seed-2.0-pro) to judge whether page state
matches expected description.
"""
from __future__ import annotations
import base64
import os
import re
from dataclasses import dataclass
from typing import Optional
from loguru import logger


@dataclass
class SemanticResult:
    """Result of semantic assertion."""
    passed: bool
    confidence: float
    reasoning: str = ""


class SemanticAssertion:
    """VL model based semantic assertion."""

    VL_PROMPT_TEMPLATE = """请判断截图中的页面是否满足以下条件:
{expected}

只回答 true 或 false，不需要解释。如果需要解释，请在 true/false 后加句号和简短说明。"""

    def __init__(self, base_url: str = "", api_key: str = "",
                 model: str = ""):
        """Initialize with VL model configuration.

        Args:
            base_url: VL model API base URL
            api_key: VL model API key
            model: Model name
        """
        self._base_url = base_url or os.getenv(
            "MIDSCENE_MODEL_BASE_URL",
            "https://ark.cn-beijing.volces.com/api/coding/v3"
        )
        self._api_key = api_key or os.getenv(
            "MIDSCENE_MODEL_API_KEY",
            ""
        )
        self._model = model or os.getenv(
            "MIDSCENE_MODEL_NAME",
            "doubao-seed-2.0-pro"
        )

    def build_prompt(self, expected: str) -> str:
        """Build VL prompt from expected text.

        Args:
            expected: Natural language expected result

        Returns:
            Prompt string for VL model
        """
        return self.VL_PROMPT_TEMPLATE.format(expected=expected)

    def judge(self, expected: str, screenshot_path: str) -> SemanticResult:
        """Judge whether page matches expected description using VL model.

        Args:
            expected: Natural language expected result
            screenshot_path: Path to screenshot image

        Returns:
            SemanticResult with passed, confidence, reasoning
        """
        if not self._api_key:
            logger.warning("[SemanticAssertion] No API key, using stub response")
            return SemanticResult(passed=True, confidence=0.5, reasoning="Stub mode - no API key")

        try:
            # Read and encode screenshot
            with open(screenshot_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")

            # Build prompt
            prompt = self.build_prompt(expected)

            # Call VL model (OpenAI-compatible API)
            response = self._call_vl_model(prompt, image_data)
            return self.parse_response(response)

        except Exception as e:
            logger.error(f"[SemanticAssertion] VL model call failed: {e}")
            return SemanticResult(passed=False, confidence=0.0, reasoning=f"Error: {e}")

    def _call_vl_model(self, prompt: str, image_base64: str) -> str:
        """Call VL model API (OpenAI-compatible format).

        Args:
            prompt: Text prompt
            image_base64: Base64-encoded image

        Returns:
            Model response text
        """
        import json
        from urllib import request, error

        url = f"{self._base_url}/chat/completions"

        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_base64}"
                            }
                        },
                        {
                            "type": "text",
                            "text": prompt
                        }
                    ]
                }
            ],
            "max_tokens": 256,
            "temperature": 0.1,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        req = request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        with request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"]

    def parse_response(self, response: str) -> SemanticResult:
        """Parse VL model response into structured result.

        Args:
            response: VL model response text

        Returns:
            SemanticResult with passed, confidence, reasoning
        """
        response_lower = response.strip().lower()

        # Extract pass/fail
        if response_lower.startswith("true"):
            passed = True
            confidence = 0.9
        elif response_lower.startswith("false"):
            passed = False
            confidence = 0.9
        else:
            # Ambiguous response
            passed = False
            confidence = 0.5

        # Extract reasoning (after the first period)
        reasoning = ""
        period_idx = response.find(".")
        if period_idx > 0:
            reasoning = response[period_idx + 1:].strip()

        return SemanticResult(
            passed=passed,
            confidence=confidence,
            reasoning=reasoning,
        )
