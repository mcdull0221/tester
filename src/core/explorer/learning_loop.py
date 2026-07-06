"""螺旋式学习循环 - 执行→观察→判预期→记录→发现新线索→回到理解/设计"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import time


class LearningPhase(Enum):
    """学习阶段"""
    UNDERSTAND = "understand"      # 理解阶段
    DESIGN = "design"              # 设计阶段
    EXECUTE = "execute"            # 执行阶段
    OBSERVE = "observe"            # 观察阶段
    JUDGE = "judge"                # 判定阶段
    RECORD = "record"              # 记录阶段
    DISCOVER = "discover"          # 发现阶段
    ADJUST = "adjust"              # 调整阶段


@dataclass
class LearningInsight:
    """学习洞察"""
    insight_type: str  # new_feature, new_risk, new_boundary, new_pattern
    description: str
    source: str  # 来源（哪个操作发现的）
    confidence: float  # 置信度 0-1
    actionable: bool  # 是否可行动
    priority: int  # 优先级 1-5


@dataclass
class LearningState:
    """学习状态"""
    current_phase: LearningPhase = LearningPhase.UNDERSTAND
    insights: List[LearningInsight] = field(default_factory=list)
    understanding: Dict[str, Any] = field(default_factory=dict)
    design_adjustments: List[str] = field(default_factory=list)
    total_iterations: int = 0
    insights_found: int = 0


class LearningLoop:
    """螺旋式学习循环
    
    核心思想：执行不是终点，而是新一轮探索的起点
    循环：执行 → 观察 → 判预期 → 记录 → 发现新线索 → 回到理解/设计
    """
    
    def __init__(self):
        self._state = LearningState()
        self._phase_handlers: Dict[LearningPhase, Callable] = {
            LearningPhase.UNDERSTAND: self._handle_understand,
            LearningPhase.DESIGN: self._handle_design,
            LearningPhase.EXECUTE: self._handle_execute,
            LearningPhase.OBSERVE: self._handle_observe,
            LearningPhase.JUDGE: self._handle_judge,
            LearningPhase.RECORD: self._handle_record,
            LearningPhase.DISCOVER: self._handle_discover,
            LearningPhase.ADJUST: self._handle_adjust,
        }
        self._iteration_history: List[Dict[str, Any]] = []
    
    def start(self, initial_context: Dict[str, Any] = None):
        """开始学习循环"""
        self._state.current_phase = LearningPhase.UNDERSTAND
        self._state.understanding = initial_context or {}
        self._state.total_iterations = 0
    
    def iterate(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """执行一次完整的学习循环
        
        Args:
            action_result: 操作结果，包含 observation, oracle_results 等
        Returns:
            学习结果，包含 insights, adjustments 等
        """
        self._state.total_iterations += 1
        
        all_results = {}
        cycle_complete = False
        
        # 执行完整循环直到回到 UNDERSTAND 阶段
        max_phases = 10  # 防止无限循环
        phase_count = 0
        
        while not cycle_complete and phase_count < max_phases:
            phase_count += 1
            current_phase = self._state.current_phase
            
            # 根据阶段选择合适的输入数据
            if current_phase in [LearningPhase.UNDERSTAND, LearningPhase.DESIGN]:
                # 理解和设计阶段使用原始输入
                phase_input = action_result
            else:
                # 其他阶段使用累积的结果
                phase_input = {**action_result, **all_results}
            
            # 执行当前阶段
            handler = self._phase_handlers.get(current_phase)
            if handler:
                result = handler(phase_input)
            else:
                result = {"next_phase": LearningPhase.EXECUTE}
            
            # 记录迭代历史
            self._iteration_history.append({
                "iteration": self._state.total_iterations,
                "phase": current_phase.value,
                "result": result,
                "timestamp": time.time(),
            })
            
            # 合并结果
            all_results.update(result)
            
            # 检查是否完成循环
            if result.get("cycle_complete"):
                cycle_complete = True
            
            # 移动到下一阶段
            next_phase = result.get("next_phase")
            if next_phase:
                self._state.current_phase = next_phase
        
        all_results["cycle_complete"] = cycle_complete
        return all_results
    
    def _handle_understand(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """理解阶段：分析当前状态"""
        # 更新理解
        page_info = action_result.get("page_info", {})
        if page_info:
            self._state.understanding["current_page"] = page_info.get("url", "")
            self._state.understanding["page_type"] = page_info.get("page_type", "")
            self._state.understanding["elements"] = page_info.get("key_elements", [])
        
        return {"next_phase": LearningPhase.DESIGN}
    
    def _handle_design(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """设计阶段：基于理解设计下一步"""
        # 检查是否有需要调整的设计
        adjustments = self._state.design_adjustments
        if adjustments:
            return {
                "next_phase": LearningPhase.EXECUTE,
                "adjustments": adjustments,
            }
        
        return {"next_phase": LearningPhase.EXECUTE}
    
    def _handle_execute(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """执行阶段：执行操作"""
        # 执行阶段只是传递到观察阶段
        return {
            "next_phase": LearningPhase.OBSERVE,
            "action": action_result.get("instruction", ""),
        }
    
    def _handle_observe(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """观察阶段：观察操作结果"""
        observation = action_result.get("observation", {})
        
        # 观察页面变化
        page_changed = observation.get("page_changed", False)
        new_elements = observation.get("new_elements", [])
        error_occurred = observation.get("error_occurred", False)
        
        return {
            "next_phase": LearningPhase.JUDGE,
            "observation": {
                "page_changed": page_changed,
                "new_elements": new_elements,
                "error_occurred": error_occurred,
            }
        }
    
    def _handle_judge(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """判定阶段：判断操作结果是否符合预期"""
        oracle_results = action_result.get("oracle_results", [])
        
        # 如果没有 oracle_results，使用提供的 judgment
        if not oracle_results:
            judgment = action_result.get("judgment", {})
            return {
                "next_phase": LearningPhase.RECORD,
                "judgment": judgment,
            }
        
        # 分析 Oracle 结果
        passed_count = sum(1 for r in oracle_results if r.get("passed", False))
        total = len(oracle_results)
        consensus = "pass" if passed_count == total else "partial" if passed_count > 0 else "fail"
        
        return {
            "next_phase": LearningPhase.RECORD,
            "judgment": {
                "consensus": consensus,
                "passed_count": passed_count,
                "total": total,
            }
        }
    
    def _handle_record(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """记录阶段：记录操作和结果"""
        # 记录到历史
        record = {
            "instruction": action_result.get("instruction", ""),
            "success": action_result.get("success", False),
            "judgment": action_result.get("judgment", {}),
        }
        
        return {"next_phase": LearningPhase.DISCOVER}
    
    def _handle_discover(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """发现阶段：发现新线索"""
        insights = []
        
        observation = action_result.get("observation", {})
        judgment = action_result.get("judgment", {})
        
        # 发现新功能
        new_elements = observation.get("new_elements", [])
        for elem in new_elements:
            if elem.get("type") in ["button", "link", "menu_item"]:
                insights.append(LearningInsight(
                    insight_type="new_feature",
                    description=f"发现新功能: {elem.get('text', '未知')}",
                    source=action_result.get("instruction", ""),
                    confidence=0.8,
                    actionable=True,
                    priority=2,
                ))
        
        # 发现新风险
        if judgment.get("consensus") == "fail":
            insights.append(LearningInsight(
                insight_type="new_risk",
                description=f"操作结果异常: {judgment}",
                source=action_result.get("instruction", ""),
                confidence=0.9,
                actionable=True,
                priority=1,
            ))
        
        # 发现新边界
        if observation.get("error_occurred"):
            insights.append(LearningInsight(
                insight_type="new_boundary",
                description=f"发现错误边界: {observation.get('error_message', '')}",
                source=action_result.get("instruction", ""),
                confidence=0.7,
                actionable=True,
                priority=2,
            ))
        
        # 更新状态
        self._state.insights.extend(insights)
        self._state.insights_found += len(insights)
        
        return {
            "next_phase": LearningPhase.ADJUST,
            "insights": [self._insight_to_dict(i) for i in insights],
        }
    
    def _handle_adjust(self, action_result: Dict[str, Any]) -> Dict[str, Any]:
        """调整阶段：基于发现调整策略"""
        insights = action_result.get("insights", [])
        
        # 根据洞察调整设计
        adjustments = []
        for insight_dict in insights:
            if insight_dict.get("actionable"):
                if insight_dict.get("insight_type") == "new_feature":
                    adjustments.append(f"探索新功能: {insight_dict.get('description', '')}")
                elif insight_dict.get("insight_type") == "new_risk":
                    adjustments.append(f"关注风险: {insight_dict.get('description', '')}")
                elif insight_dict.get("insight_type") == "new_boundary":
                    adjustments.append(f"测试边界: {insight_dict.get('description', '')}")
        
        self._state.design_adjustments.extend(adjustments)
        
        # 回到理解阶段，开始新一轮迭代
        return {
            "next_phase": LearningPhase.UNDERSTAND,
            "adjustments": adjustments,
            "cycle_complete": True,
        }
    
    def _insight_to_dict(self, insight: LearningInsight) -> Dict[str, Any]:
        """将洞察转换为字典"""
        return {
            "insight_type": insight.insight_type,
            "description": insight.description,
            "source": insight.source,
            "confidence": insight.confidence,
            "actionable": insight.actionable,
            "priority": insight.priority,
        }
    
    def get_state(self) -> Dict[str, Any]:
        """获取学习状态"""
        return {
            "current_phase": self._state.current_phase.value,
            "total_iterations": self._state.total_iterations,
            "insights_found": self._state.insights_found,
            "pending_adjustments": len(self._state.design_adjustments),
        }
    
    def get_insights(self) -> List[Dict[str, Any]]:
        """获取所有洞察"""
        return [self._insight_to_dict(i) for i in self._state.insights]
    
    def get_adjustments(self) -> List[str]:
        """获取待执行的调整"""
        return self._state.design_adjustments.copy()
    
    def clear_adjustments(self):
        """清空待执行的调整"""
        self._state.design_adjustments.clear()
