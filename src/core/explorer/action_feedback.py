from dataclasses import dataclass
from typing import Optional

@dataclass
class ActionFeedback:
    """执行结果反馈"""
    action_id: str           # 动作唯一ID
    instruction: str         # 原始指令
    success: bool            # 执行结果
    error_type: Optional[str]  # 错误类型（element_not_found等）
    page_url: str            # 执行前页面
    result_url: Optional[str]  # 执行后页面
    duration_ms: int         # 执行耗时
    timestamp: float         # 时间戳
