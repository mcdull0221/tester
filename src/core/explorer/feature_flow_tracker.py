import uuid
from dataclasses import dataclass, field
from typing import List, Optional
from src.core.explorer.action_feedback import ActionFeedback

@dataclass
class ActionRecord:
    """操作记录"""
    action_id: str
    instruction: str
    success: bool
    page_url: str
    result_url: Optional[str]

@dataclass
class FeatureFlow:
    """功能流程"""
    flow_id: str
    trigger: str              # 触发元素
    start_url: str            # 开始时的 URL
    module: str = ""          # 所属模块
    steps: List[ActionRecord] = field(default_factory=list)
    success: Optional[bool] = None
    end_url: Optional[str] = None
    confidence: float = 0.0

class FeatureFlowTracker:
    """功能流程追踪器"""
    
    def __init__(self):
        self._current_flow: Optional[FeatureFlow] = None
        self._flow_stack: List[FeatureFlow] = []
        self.completed_flows: List[FeatureFlow] = []
    
    def start_flow(self, trigger: str, start_url: str, module: str = "") -> str:
        """开始一个新的功能流程"""
        flow_id = str(uuid.uuid4())[:8]
        flow = FeatureFlow(
            flow_id=flow_id,
            trigger=trigger,
            start_url=start_url,
            module=module
        )
        self._flow_stack.append(flow)
        self._current_flow = flow
        return flow_id
    
    def end_flow(self, flow_id: str, success: bool):
        """结束当前功能流程"""
        if self._current_flow and self._current_flow.flow_id == flow_id:
            self._current_flow.success = success
            self._current_flow.end_url = self._current_flow.steps[-1].result_url if self._current_flow.steps else None
            
            # 计算置信度
            if self._current_flow.steps:
                success_count = len([s for s in self._current_flow.steps if s.success])
                self._current_flow.confidence = success_count / len(self._current_flow.steps)
            
            self.completed_flows.append(self._current_flow)
            self._flow_stack.pop()
            self._current_flow = self._flow_stack[-1] if self._flow_stack else None
    
    def get_current_flow(self) -> Optional[FeatureFlow]:
        """获取当前 Flow"""
        return self._current_flow
    
    def aggregate_flows(self, history: List[ActionFeedback]) -> List[FeatureFlow]:
        """从操作历史中聚合 FeatureFlow"""
        flows = []
        current_flow = None
        
        for action in history:
            # 已在 Flow 中时，优先检查是否结束
            if current_flow and self._is_flow_end(action):
                record = ActionRecord(
                    action_id=action.action_id,
                    instruction=action.instruction,
                    success=action.success,
                    page_url=action.page_url,
                    result_url=action.result_url
                )
                current_flow.steps.append(record)
                
                # 计算置信度
                success_count = len([s for s in current_flow.steps if s.success])
                current_flow.confidence = success_count / len(current_flow.steps)
                current_flow.end_url = action.result_url
                
                flows.append(current_flow)
                current_flow = None
            elif current_flow:
                record = ActionRecord(
                    action_id=action.action_id,
                    instruction=action.instruction,
                    success=action.success,
                    page_url=action.page_url,
                    result_url=action.result_url
                )
                current_flow.steps.append(record)
            elif self._is_flow_start(action):
                # 不在 Flow 中时，检查是否开始新 Flow
                current_flow = FeatureFlow(
                    flow_id=str(uuid.uuid4())[:8],
                    trigger=action.instruction,
                    start_url=action.page_url
                )
        
        return flows
    
    def _is_flow_start(self, action: ActionFeedback) -> bool:
        """判断是否是 Flow 开始"""
        # 简单启发式：点击按钮后 URL 变化或出现弹窗
        return action.success and action.result_url != action.page_url
    
    def _is_flow_end(self, action: ActionFeedback) -> bool:
        """判断是否是 Flow 结束"""
        # 简单启发式：提交/关闭/返回操作
        end_keywords = ["提交", "保存", "关闭", "取消", "返回"]
        return any(kw in action.instruction for kw in end_keywords)
