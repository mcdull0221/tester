"""LLM 大脑 - 用 LLM 进行自主决策和规划"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from enum import Enum
import json
import time


class BrainState(Enum):
    """大脑状态"""
    IDLE = "idle"
    THINKING = "thinking"
    PLANNING = "planning"
    EXECUTING = "executing"
    LEARNING = "learning"


@dataclass
class Tool:
    """工具"""
    name: str
    description: str
    parameters: Dict[str, Any]
    callback: Callable


@dataclass
class ActionPlan:
    """行动计划"""
    goal: str
    steps: List[Dict[str, Any]]
    current_step: int = 0
    created_at: float = 0.0


@dataclass
class BrainContext:
    """大脑上下文"""
    current_url: str = ""
    page_type: str = ""
    page_summary: str = ""
    key_elements: List[Dict[str, Any]] = field(default_factory=list)
    history: List[Dict[str, Any]] = field(default_factory=list)
    memory: Dict[str, Any] = field(default_factory=dict)
    tools: List[Tool] = field(default_factory=list)


class LLMBrain:
    """LLM 大脑 - 用 LLM 进行自主决策和规划
    
    核心能力：
    1. 自主决策：理解当前状态，决定下一步操作
    2. 多步规划：规划多步操作来完成目标
    3. 工具调用：调用各种工具执行操作
    4. 记忆系统：记住过去操作和结果
    5. 学习能力：从经验中学习并改进
    """
    
    def __init__(self, llm_callback: Callable = None):
        self._llm_callback = llm_callback
        self._state = BrainState.IDLE
        self._context = BrainContext()
        self._tools: Dict[str, Tool] = {}
        self._memory: List[Dict[str, Any]] = []
        self._current_plan: Optional[ActionPlan] = None
        self._learning_data: List[Dict[str, Any]] = []
    
    def register_tool(self, tool: Tool):
        """注册工具"""
        self._tools[tool.name] = tool
    
    def think(self, context: BrainContext) -> str:
        """思考：理解当前状态，决定下一步操作"""
        self._state = BrainState.THINKING
        self._context = context
        
        # 构建思考提示
        prompt = self._build_think_prompt(context)
        
        # 调用 LLM 进行思考
        if self._llm_callback:
            try:
                response = self._llm_callback(prompt)
                
                # 处理不同类型的响应
                if isinstance(response, dict):
                    # 直接是字典，使用它
                    decision = response
                elif isinstance(response, str):
                    # 尝试解析 JSON 字符串
                    try:
                        decision = json.loads(response)
                    except json.JSONDecodeError:
                        # JSON 解析失败，使用启发式规则
                        return self._heuristic_think(context)
                else:
                    return self._heuristic_think(context)
                
                # 从决策中提取动作和目标
                action = decision.get("action", "")
                target = decision.get("target", "")
                
                # 转换为指令
                if action == "click":
                    result = f"点击「{target}」按钮"
                elif action == "navigate":
                    result = f"导航到 {target}"
                elif action == "input":
                    result = f"在输入框中输入「{target}」"
                elif action == "scroll":
                    result = "向下滚动页面查看更多内容"
                else:
                    result = f"执行 {action} 操作"
                
                self._state = BrainState.IDLE
                return result
            except Exception as e:
                print(f"  [LLM Brain] 思考失败: {e}")
                return self._heuristic_think(context)
        
        # 降级到启发式规则
        return self._heuristic_think(context)
    
    def plan(self, goal: str) -> ActionPlan:
        """规划：制定行动计划"""
        self._state = BrainState.PLANNING
        
        # 构建规划提示
        prompt = self._build_plan_prompt(goal)
        
        # 调用 LLM 进行规划
        if self._llm_callback:
            response = self._llm_callback(prompt)
            try:
                plan_data = json.loads(response)
                self._current_plan = ActionPlan(
                    goal=goal,
                    steps=plan_data.get("steps", []),
                    created_at=time.time()
                )
                self._state = BrainState.IDLE
                return self._current_plan
            except json.JSONDecodeError:
                pass
        
        # 降级到简单规划
        self._current_plan = ActionPlan(
            goal=goal,
            steps=[{"action": "explore", "target": "current_page"}],
            created_at=time.time()
        )
        self._state = BrainState.IDLE
        return self._current_plan
    
    def decide(self, context: BrainContext) -> str:
        """决策：基于当前状态和计划，决定下一步操作"""
        self._state = BrainState.THINKING
        
        # 如果有当前计划，执行计划中的下一步
        if self._current_plan and self._current_plan.current_step < len(self._current_plan.steps):
            step = self._current_plan.steps[self._current_plan.current_step]
            self._current_plan.current_step += 1
            return self._execute_step(step, context)
        
        # 否则，进行思考
        return self.think(context)
    
    def observe(self, action_result: Dict[str, Any]):
        """观察：观察操作结果"""
        # 记录到记忆
        self._memory.append({
            "timestamp": time.time(),
            "action": action_result.get("action", ""),
            "result": action_result,
            "context": {
                "url": self._context.current_url,
                "page_type": self._context.page_type,
            }
        })
        
        # 记录到学习数据
        self._learning_data.append({
            "timestamp": time.time(),
            "action": action_result.get("action", ""),
            "success": action_result.get("success", False),
            "feedback": action_result.get("feedback", ""),
        })
    
    def learn(self):
        """学习：从经验中学习"""
        self._state = BrainState.LEARNING
        
        # 分析学习数据
        if not self._learning_data:
            return
        
        # 计算成功率
        success_count = sum(1 for d in self._learning_data if d.get("success"))
        total = len(self._learning_data)
        success_rate = success_count / total if total > 0 else 0
        
        # 分析常见操作
        action_counts = {}
        for d in self._learning_data:
            action = d.get("action", "")
            action_counts[action] = action_counts.get(action, 0) + 1
        
        # 记录学习结果
        self._context.memory["success_rate"] = success_rate
        self._context.memory["common_actions"] = action_counts
        self._context.memory["total_actions"] = total
        
        self._state = BrainState.IDLE
    
    def _build_think_prompt(self, context: BrainContext) -> str:
        """构建思考提示"""
        # 安全处理列表切片
        key_elements = context.key_elements[:5] if isinstance(context.key_elements, list) else []
        history = context.history[-5:] if isinstance(context.history, list) else []
        tools = context.tools[:5] if isinstance(context.tools, list) else []
        
        prompt = f"""你是一个智能测试助手，正在测试一个 Web 应用。

当前状态：
- URL: {context.current_url}
- 页面类型: {context.page_type}
- 页面摘要: {context.page_summary}
- 页面元素: {json.dumps(key_elements, ensure_ascii=False)}

历史操作:
{json.dumps(history, ensure_ascii=False)}

可用工具:
{json.dumps([{"name": t.name, "description": t.description} for t in tools], ensure_ascii=False)}

请分析当前状态，决定下一步操作。返回 JSON 格式：
{{
    "action": "操作类型（click/navigate/input/scroll/assert）",
    "target": "操作目标（元素文本或 URL）",
    "reason": "选择这个操作的原因"
}}"""
        return prompt
    
    def _build_plan_prompt(self, goal: str) -> str:
        """构建规划提示"""
        prompt = f"""你是一个智能测试助手，需要制定一个测试计划。

目标: {goal}

当前页面:
- URL: {self._context.current_url}
- 页面类型: {self._context.page_type}
- 页面元素: {json.dumps(self._context.key_elements[:5], ensure_ascii=False)}

请制定一个多步测试计划。返回 JSON 格式：
{{
    "steps": [
        {{"action": "操作类型", "target": "操作目标", "description": "操作描述"}},
        ...
    ]
}}"""
        return prompt
    
    def _execute_step(self, step: Dict[str, Any], context: BrainContext) -> str:
        """执行计划中的一步"""
        action = step.get("action", "")
        target = step.get("target", "")
        
        if action == "click":
            return f"点击「{target}」按钮"
        elif action == "navigate":
            return f"导航到 {target}"
        elif action == "input":
            return f"在输入框中输入「{target}」"
        elif action == "scroll":
            return "向下滚动页面查看更多内容"
        elif action == "assert":
            return f"验证 {target}"
        else:
            return f"执行 {action} 操作"
    
    def _heuristic_think(self, context: BrainContext) -> str:
        """启发式思考（LLM 不可用时的降级方案）"""
        # 基于规则的简单决策
        if context.key_elements:
            # 找到可点击的元素（处理 dict 和 str 两种格式）
            clickable = []
            for e in context.key_elements:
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
                    return f"点击「{action_buttons[0].get('text', '按钮')}」按钮"
                return f"点击「{clickable[0].get('text', '按钮')}」按钮"
        
        return "向下滚动页面查看更多内容"
    
    def get_memory(self) -> List[Dict[str, Any]]:
        """获取记忆"""
        return self._memory
    
    def get_learning_data(self) -> List[Dict[str, Any]]:
        """获取学习数据"""
        return self._learning_data
    
    def get_state(self) -> Dict[str, Any]:
        """获取大脑状态"""
        return {
            "state": self._state.value,
            "memory_size": len(self._memory),
            "learning_data_size": len(self._learning_data),
            "current_plan": self._current_plan.goal if self._current_plan else None,
            "tools_count": len(self._tools),
        }
