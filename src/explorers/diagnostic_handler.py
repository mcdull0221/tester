"""Diagnostic Handler — analyze failure reasons."""
from __future__ import annotations
import re
from loguru import logger


class DiagnosticHandler:
    """Diagnose failure reasons from error messages."""

    ERROR_PATTERNS = {
        "timeout": {
            "patterns": [r"timeout", r"timed out", r"TimeoutError"],
            "suggestion": "页面加载超时，可能是网络问题或页面复杂度高。建议增加等待时间或简化操作。",
        },
        "selector_not_found": {
            "patterns": [r"selector.*not found", r"element.*not found", r"Target closed"],
            "suggestion": "元素选择器失效，可能是页面结构变化。建议更新选择器或使用 VL 模型定位。",
        },
        "login_required": {
            "patterns": [r"/auth/login", r"/auth/qrcode-login", r"redirect.*login"],
            "suggestion": "需要登录认证。请确保 auth_state.json 有效或手动登录。",
        },
        "network_error": {
            "patterns": [r"net::ERR", r"DNS", r"ECONNREFUSED", r"connection refused"],
            "suggestion": "网络连接失败，请检查网络或 URL 是否正确。",
        },
        "element_not_visible": {
            "patterns": [r"not visible", r"hidden", r"display.*none"],
            "suggestion": "元素不可见，可能被遮挡或未加载。建议等待页面渲染完成。",
        },
        "vl_api_error": {
            "patterns": [r"VL.*error", r"API.*timeout", r"model.*error"],
            "suggestion": "VL 模型调用失败，可能是 API Key 无效或模型服务异常。",
        },
    }

    def diagnose(self, error_message: str) -> dict:
        """Diagnose failure reason from error message."""
        error_lower = error_message.lower()
        for root_cause, config in self.ERROR_PATTERNS.items():
            for pattern in config["patterns"]:
                if re.search(pattern, error_lower):
                    return {
                        "root_cause": root_cause,
                        "suggestion": config["suggestion"],
                        "confidence": 0.8,
                        "original_error": error_message,
                    }
        return {
            "root_cause": "unknown",
            "suggestion": "未识别的错误类型，请检查日志或手动调试。",
            "confidence": 0.3,
            "original_error": error_message,
        }

    def get_retry_recommendation(self, diagnosis: dict) -> dict:
        """Get retry recommendation based on diagnosis."""
        root_cause = diagnosis.get("root_cause", "unknown")
        if root_cause in ("timeout", "element_not_visible"):
            return {"should_retry": True, "delay": 3, "strategy": "wait_longer"}
        elif root_cause == "selector_not_found":
            return {"should_retry": True, "delay": 2, "strategy": "use_vl_fallback"}
        elif root_cause == "login_required":
            return {"should_retry": False, "delay": 0, "strategy": "manual_login"}
        elif root_cause == "vl_api_error":
            return {"should_retry": True, "delay": 5, "strategy": "retry_vl"}
        else:
            return {"should_retry": False, "delay": 0, "strategy": "skip"}
