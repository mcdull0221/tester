"""自主决策循环 - 类似 Hermes 的 Agent Loop"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import time
import json


class LoopPhase(Enum):
    """循环阶段"""
    OBSERVE = "observe"      # 观察
    THINK = "think"          # 思考
    PLAN = "plan"            # 规划
    ACT = "act"              # 执行
    REFLECT = "reflect"      # 反思
    LEARN = "learn"          # 学习


@dataclass
class Observation:
    """观察结果"""
    url: str
    page_type: str
    page_summary: str
    key_elements: List[Dict[str, Any]]
    screenshot: Optional[str] = None
    timestamp: float = 0.0


@dataclass
class Decision:
    """决策"""
    action: str
    target: str
    reason: str
    confidence: float = 0.0
    alternatives: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class ActionResult:
    """操作结果"""
    action: str
    target: str
    success: bool
    result_url: str = ""
    error: str = ""
    duration_ms: int = 0


@dataclass
class Reflection:
    """反思"""
    what_worked: List[str]
    what_failed: List[str]
    lessons_learned: List[str]
    adjustments: List[str]


class AgentLoop:
    """自主决策循环 - 类似 Hermes 的 Agent Loop
    
    核心循环：observe → think → plan → act → observe → think → ...
    
    特点：
    1. 持续观察：每步都观察页面状态
    2. 自主思考：基于观察结果进行思考
    3. 智能规划：制定行动计划
    4. 果断执行：执行计划中的操作
    5. 深度反思：分析操作结果
    6. 持续学习：从经验中学习并改进
    """
    
    def __init__(self, brain=None, adapter=None):
        self._brain = brain
        self._adapter = adapter
        self._phase = LoopPhase.OBSERVE
        self._iteration = 0
        self._max_iterations = 20
        
        # 历史记录
        self._observations: List[Observation] = []
        self._decisions: List[Decision] = []
        self._actions: List[ActionResult] = []
        self._reflections: List[Reflection] = []
        
        # 学习数据
        self._learning_data: List[Dict[str, Any]] = []
        self._knowledge_base: Dict[str, Any] = {
            "successful_patterns": [],
            "failed_patterns": [],
            "page_types": {},
            "element_effectiveness": {},
        }
        
        # 当前状态
        self._current_observation: Optional[Observation] = None
        self._current_decision: Optional[Decision] = None
        self._current_plan: List[Dict[str, Any]] = []
        self._plan_index: int = 0
    
    def run(self, target_url: str, max_iterations: int = 20) -> Dict[str, Any]:
        """运行自主决策循环"""
        self._max_iterations = max_iterations
        results = {
            "iterations": 0,
            "observations": [],
            "decisions": [],
            "actions": [],
            "reflections": [],
            "learning_data": [],
        }
        
        print(f"\n{'='*60}")
        print("自主决策循环开始")
        print(f"目标: {target_url}")
        print(f"最大迭代次数: {max_iterations}")
        print(f"{'='*60}\n")
        
        for i in range(max_iterations):
            self._iteration = i + 1
            print(f"\n--- 迭代 {self._iteration}/{max_iterations} ---")
            
            # 1. 观察
            observation = self._observe(target_url)
            results["observations"].append(observation.__dict__)
            
            # 2. 思考
            decision = self._think(observation)
            results["decisions"].append(decision.__dict__)
            
            # 3. 规划（如果需要）
            if not self._current_plan or self._plan_index >= len(self._current_plan):
                self._plan(decision)
            
            # 4. 执行
            action_result = self._act()
            results["actions"].append(action_result.__dict__)
            
            # 5. 清空计划（执行完成后）
            if self._plan_index >= len(self._current_plan):
                self._current_plan = []
                self._plan_index = 0
            
            # 5. 反思
            reflection = self._reflect(observation, decision, action_result)
            results["reflections"].append(reflection.__dict__)
            
            # 6. 学习
            self._learn(observation, decision, action_result, reflection)
            
            results["iterations"] = self._iteration
            
            # 检查是否应该停止
            if self._should_stop():
                print(f"\n循环停止原因: {self._get_stop_reason()}")
                break
        
        print(f"\n{'='*60}")
        print("自主决策循环结束")
        print(f"总迭代次数: {results['iterations']}")
        print(f"{'='*60}\n")
        
        return results
    
    def _observe(self, target_url: str) -> Observation:
        """观察：获取当前页面状态"""
        print("[观察] 获取页面状态...")
        
        # 获取当前 URL
        current_url = target_url
        if self._adapter:
            try:
                info = self._adapter.get_page_info()
                current_url = info.get("url", target_url)
            except Exception:
                pass
        
        # 使用 VL 获取页面信息
        page_type = "unknown"
        page_summary = ""
        key_elements = []
        
        if self._adapter:
            try:
                query = "Return JSON with: page_type, page_summary, key_elements"
                page_info = self._adapter.query_page(query)
                if isinstance(page_info, dict):
                    page_type = page_info.get("page_type", "unknown")
                    page_summary = page_info.get("page_summary", "")
                    key_elements = page_info.get("key_elements", [])
            except Exception as e:
                print(f"  [观察] VL 查询失败: {e}")
        
        observation = Observation(
            url=current_url,
            page_type=page_type,
            page_summary=page_summary,
            key_elements=key_elements,
            timestamp=time.time()
        )
        
        self._current_observation = observation
        self._observations.append(observation)
        
        print(f"  URL: {current_url}")
        print(f"  页面类型: {page_type}")
        print(f"  元素数量: {len(key_elements)}")
        
        return observation
    
    def _think(self, observation: Observation) -> Decision:
        """思考：基于观察结果进行思考"""
        print("[思考] 分析当前状态...")
        
        # 构建思考上下文
        context = {
            "observation": observation.__dict__,
            "history": [a.__dict__ for a in self._actions[-5:]],
            "knowledge": self._knowledge_base,
            "iteration": self._iteration,
        }
        
        # 使用 LLM Brain 进行思考
        if self._brain:
            try:
                # 调用 LLM Brain 的 think 方法
                from src.core.explorer.llm_brain import BrainContext
                brain_context = BrainContext(
                    current_url=observation.url,
                    page_type=observation.page_type,
                    page_summary=observation.page_summary,
                    key_elements=observation.key_elements,
                    history=[a.__dict__ for a in self._actions[-5:]],
                    memory=self._knowledge_base,
                )
                response = self._brain.think(brain_context)
                
                # 解析 LLM 响应
                try:
                    decision_data = json.loads(response)
                    decision = Decision(
                        action=decision_data.get("action", "scroll"),
                        target=decision_data.get("target", ""),
                        reason=decision_data.get("reason", "LLM 决策"),
                        confidence=0.8,
                    )
                except json.JSONDecodeError:
                    # 解析失败，使用启发式规则
                    decision = self._heuristic_think(observation)
            except Exception as e:
                print(f"  [思考] LLM Brain 失败: {e}")
                decision = self._heuristic_think(observation)
        else:
            decision = self._heuristic_think(observation)
        
        self._current_decision = decision
        self._decisions.append(decision)
        
        print(f"  决策: {decision.action} {decision.target}")
        print(f"  原因: {decision.reason}")
        
        return decision
    
    def _heuristic_think(self, observation: Observation) -> Decision:
        """启发式思考（LLM 不可用时的降级方案）"""
        # 基于规则的简单决策
        if observation.key_elements:
            # 找到可点击的元素（处理 dict 和 str 两种格式）
            clickable = []
            for e in observation.key_elements:
                if isinstance(e, dict):
                    text = (e.get("text", "") or "").strip()
                    elem_type = e.get("type", "")
                    # 跳过无文本或结构性元素
                    if not text or len(text) < 2:
                        continue
                    # 跳过纯结构/容器类型
                    if elem_type in ("header", "statistics", "statistics_cards",
                                     "container", "layout", "div", "section"):
                        continue
                    clickable.append(e)
                elif isinstance(e, str):
                    text = e.strip()
                    if text and len(text) >= 2:
                        clickable.append({"text": text, "type": "button"})
            
            if clickable:
                # 优先选择操作类按钮
                action_keywords = ["创建", "编辑", "删除", "查看", "详情", "订单", "用户",
                                   "搜索", "查询", "提交", "保存", "新增", "添加", "导出"]
                action_buttons = [b for b in clickable 
                                if any(kw in b.get("text", "") for kw in action_keywords)]
                if action_buttons:
                    return Decision(
                        action="click",
                        target=action_buttons[0].get("text", "按钮"),
                        reason="选择操作类按钮进行测试",
                        confidence=0.6,
                    )
                return Decision(
                    action="click",
                    target=clickable[0].get("text", "按钮"),
                    reason="选择第一个可点击元素",
                    confidence=0.5,
                )
        
        return Decision(
            action="scroll",
            target="",
            reason="页面无可点击元素，滚动查看更多内容",
            confidence=0.4,
        )
    
    def _plan(self, decision: Decision):
        """规划：制定行动计划"""
        print("[规划] 制定行动计划...")
        
        # 基于决策制定计划（简单计划，只执行主要操作）
        if decision.action == "click":
            self._current_plan = [
                {"action": "click", "target": decision.target},
            ]
        elif decision.action == "navigate":
            self._current_plan = [
                {"action": "navigate", "target": decision.target},
            ]
        elif decision.action == "scroll":
            self._current_plan = [
                {"action": "scroll", "target": ""},
            ]
        else:
            self._current_plan = [
                {"action": decision.action, "target": decision.target},
            ]
        
        self._plan_index = 0
        print(f"  计划: {len(self._current_plan)} 步")
    
    def _act(self) -> ActionResult:
        """执行：执行计划中的操作"""
        print("[执行] 执行操作...")
        
        if not self._current_plan or self._plan_index >= len(self._current_plan):
            return ActionResult(
                action="none",
                target="",
                success=False,
                error="没有可执行的计划"
            )
        
        step = self._current_plan[self._plan_index]
        self._plan_index += 1
        
        action = step.get("action", "")
        target = step.get("target", "")
        
        start_time = time.time()
        success = False
        result_url = ""
        error = ""
        
        # 执行操作
        if self._adapter:
            try:
                if action == "click":
                    result = self._adapter.act_planning(f"点击「{target}」按钮")
                    success = not result.get("error")
                    if success:
                        result_url = self._adapter.get_page_info().get("url", "")
                elif action == "navigate":
                    self._adapter.navigate(target)
                    success = True
                    result_url = target
                elif action == "scroll":
                    result = self._adapter.act_planning("向下滚动页面")
                    success = not result.get("error")
                else:
                    error = f"未知操作: {action}"
            except Exception as e:
                error = str(e)
        else:
            error = "没有适配器"
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        action_result = ActionResult(
            action=action,
            target=target,
            success=success,
            result_url=result_url,
            error=error,
            duration_ms=duration_ms,
        )
        
        self._actions.append(action_result)
        
        status = "✓ 成功" if success else "✗ 失败"
        print(f"  {status}: {action} {target}")
        if error:
            print(f"  错误: {error}")
        
        return action_result
    
    def _reflect(self, observation: Observation, decision: Decision, 
                 action_result: ActionResult) -> Reflection:
        """反思：分析操作结果"""
        print("[反思] 分析操作结果...")
        
        what_worked = []
        what_failed = []
        lessons_learned = []
        adjustments = []
        
        # 分析成功
        if action_result.success:
            what_worked.append(f"成功执行 {action_result.action}")
            if action_result.result_url != observation.url:
                what_worked.append(f"页面变化: {observation.url} -> {action_result.result_url}")
                lessons_learned.append("页面跳转成功")
        
        # 分析失败
        if not action_result.success:
            what_failed.append(f"执行失败: {action_result.error}")
            if "element_not_found" in str(action_result.error):
                adjustments.append("元素不存在，尝试其他元素")
            elif "timeout" in str(action_result.error).lower():
                adjustments.append("操作超时，尝试等待或刷新")
        
        # 分析决策质量
        if decision.confidence < 0.5:
            adjustments.append("决策置信度低，需要更深入分析")
        
        reflection = Reflection(
            what_worked=what_worked,
            what_failed=what_failed,
            lessons_learned=lessons_learned,
            adjustments=adjustments,
        )
        
        self._reflections.append(reflection)
        
        if what_worked:
            print(f"  成功: {what_worked}")
        if what_failed:
            print(f"  失败: {what_failed}")
        if lessons_learned:
            print(f"  经验: {lessons_learned}")
        
        return reflection
    
    def _learn(self, observation: Observation, decision: Decision,
               action_result: ActionResult, reflection: Reflection):
        """学习：从经验中学习"""
        # 记录学习数据
        learning_entry = {
            "iteration": self._iteration,
            "url": observation.url,
            "page_type": observation.page_type,
            "action": action_result.action,
            "target": action_result.target,
            "success": action_result.success,
            "reason": decision.reason,
            "confidence": decision.confidence,
            "lessons": reflection.lessons_learned,
            "adjustments": reflection.adjustments,
        }
        self._learning_data.append(learning_entry)
        
        # 更新知识库
        self._update_knowledge_base(observation, decision, action_result, reflection)
    
    def _update_knowledge_base(self, observation: Observation, decision: Decision,
                               action_result: ActionResult, reflection: Reflection):
        """更新知识库"""
        # 更新页面类型统计
        page_type = observation.page_type
        if page_type not in self._knowledge_base["page_types"]:
            self._knowledge_base["page_types"][page_type] = {"count": 0, "success_rate": 0}
        self._knowledge_base["page_types"][page_type]["count"] += 1
        
        # 更新元素有效性
        for elem in observation.key_elements:
            # 处理 dict 和 str 两种格式
            if isinstance(elem, dict):
                elem_text = elem.get("text", "")
            elif isinstance(elem, str):
                elem_text = elem
            else:
                continue
            
            if elem_text:
                if elem_text not in self._knowledge_base["element_effectiveness"]:
                    self._knowledge_base["element_effectiveness"][elem_text] = {"clicks": 0, "successes": 0}
                self._knowledge_base["element_effectiveness"][elem_text]["clicks"] += 1
                if action_result.success and action_result.target == elem_text:
                    self._knowledge_base["element_effectiveness"][elem_text]["successes"] += 1
        
        # 记录成功/失败模式
        if action_result.success:
            pattern = f"{observation.page_type}:{action_result.action}"
            if pattern not in self._knowledge_base["successful_patterns"]:
                self._knowledge_base["successful_patterns"].append(pattern)
        else:
            pattern = f"{observation.page_type}:{action_result.action}"
            if pattern not in self._knowledge_base["failed_patterns"]:
                self._knowledge_base["failed_patterns"].append(pattern)
    
    def _should_stop(self) -> bool:
        """检查是否应该停止"""
        # 检查迭代次数
        if self._iteration >= self._max_iterations:
            return True
        
        # 检查连续失败
        if len(self._actions) >= 3:
            recent_actions = self._actions[-3:]
            if all(not a.success for a in recent_actions):
                return True
        
        return False
    
    def _get_stop_reason(self) -> str:
        """获取停止原因"""
        if self._iteration >= self._max_iterations:
            return "达到最大迭代次数"
        
        if len(self._actions) >= 3:
            recent_actions = self._actions[-3:]
            if all(not a.success for a in recent_actions):
                return "连续 3 次操作失败"
        
        return "正常结束"
    
    def get_summary(self) -> Dict[str, Any]:
        """获取总结"""
        total_actions = len(self._actions)
        successful_actions = sum(1 for a in self._actions if a.success)
        success_rate = successful_actions / total_actions if total_actions > 0 else 0
        
        return {
            "iterations": self._iteration,
            "total_actions": total_actions,
            "successful_actions": successful_actions,
            "success_rate": f"{success_rate:.0%}",
            "observations": len(self._observations),
            "decisions": len(self._decisions),
            "reflections": len(self._reflections),
            "learning_entries": len(self._learning_data),
            "knowledge_base": {
                "page_types": len(self._knowledge_base["page_types"]),
                "elements": len(self._knowledge_base["element_effectiveness"]),
                "successful_patterns": len(self._knowledge_base["successful_patterns"]),
                "failed_patterns": len(self._knowledge_base["failed_patterns"]),
            },
        }
