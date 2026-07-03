from dataclasses import dataclass
from typing import Optional, Dict, List

@dataclass
class RecoveryAction:
    """恢复动作"""
    type: str  # "retry", "fallback", "skip"
    action: Optional[str] = None  # 具体动作名称
    target: Optional[str] = None  # fallback 目标
    retry_count: int = 0

class ErrorRecovery:
    """错误分类恢复策略"""
    
    RECOVERY_STRATEGIES = {
        "element_not_found": {
            "max_retries": 2,
            "actions": ["wait_and_retry", "scroll_to_find"],
            "fallback": "skip_element"
        },
        "element_blocked": {
            "max_retries": 1,
            "actions": ["scroll_to_element", "close_overlay"],
            "fallback": "try_next_element"
        },
        "network_error": {
            "max_retries": 3,
            "actions": ["retry_request"],
            "fallback": "navigate_back"
        },
        "page_load_timeout": {
            "max_retries": 1,
            "actions": ["refresh_page"],
            "fallback": "navigate_back"
        },
        "auth_expired": {
            "max_retries": 1,
            "actions": ["auto_login"],
            "fallback": "stop_exploration"
        },
        "confirmation_dialog": {
            "max_retries": 1,
            "actions": ["check_context"],
            "fallback": "screenshot_and_report"
        },
        "element_disabled": {
            "max_retries": 0,
            "actions": ["skip_element"],
            "fallback": "try_next_element"
        },
        "unexpected_redirect": {
            "max_retries": 0,
            "actions": ["evaluate_redirect_reason"],
            "fallback": "navigate_to_last_good_url"
        },
    }
    
    def recover(self, error_type: str, context: dict) -> RecoveryAction:
        """根据错误类型返回恢复动作"""
        strategy = self.RECOVERY_STRATEGIES.get(error_type)
        if not strategy:
            return RecoveryAction(type="skip")
        
        retry_count = context.get("retry_count", 0)
        if retry_count >= strategy.get("max_retries", 0):
            return RecoveryAction(type="fallback", target=strategy["fallback"])
        
        actions = strategy.get("actions", ["wait_and_retry"])
        return RecoveryAction(
            type="retry",
            action=actions[retry_count % len(actions)],
            retry_count=retry_count + 1
        )
