"""Explorer agent — orchestrates AI-driven exploratory testing with path tracking.

Uses MidsceneBridge for AI-driven visual automation (replaces custom VL pipeline).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from src.adapters.base_adapter import BaseAdapter
from src.core.explorer.test_designer import TestDesigner
from src.core.explorer.test_case_designer import TestCaseDesigner
from src.core.explorer.state_manager import StateManager
from src.core.explorer.error_recovery import ErrorRecovery
from src.core.explorer.action_feedback import ActionFeedback
from src.core.explorer.system_map import SystemMap
from src.core.explorer.feature_flow_tracker import FeatureFlowTracker
from src.core.explorer.decision_engine import DecisionEngine
from src.core.explorer.heuristic_rules import DecisionContext
from src.core.explorer.adaptive_learner import AdaptiveLearner
from src.core.explorer.vl_cache import vl_cache
from src.core.explorer.context_collector import ContextCollector
from src.core.explorer.risk_assessor import RiskAssessor
from src.core.explorer.oracle_engine import OracleEngine, ActionObservation
from src.core.explorer.coverage_model import CoverageModel, ExitCriteria
from src.core.explorer.learning_loop import LearningLoop
from src.core.explorer.llm_brain import LLMBrain, BrainContext, Tool
from src.core.explorer.agent_loop import AgentLoop


@dataclass
class StopConditions:
    """Exploration stop conditions."""
    coverage_stop: bool = True
    saturation_steps: int = 10
    max_steps: int = 100
    max_tokens: int = 500000
    max_wall_clock_sec: int = 1800


class ExplorerAgent:
    """AI-driven exploratory testing agent with exploration tree tracking."""

    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        self._db_path = db_path
        self._adapter: BaseAdapter | None = None
        self._stop = StopConditions()
        self._step_count = 0
        self._consecutive_no_new = 0
        self._action_history: list[dict] = []
        self._designer = TestDesigner()
        self._case_designer = TestCaseDesigner()

        # Exploration tree state
        self._discovered_pages: dict[str, dict] = {}
        self._current_url: str = ""
        self._path_id: str = ""
        self._path_steps: list[dict] = []
        self._all_generated_cases: list[dict] = []
        self._store = None
        self._explore_start_time: float = 0
        self._last_good_url: str = ""
        self._recent_instructions: list[str] = []
        self._max_recent_instructions: int = 3
        self._last_instruction_url: str = ""
        self._last_page_url: str = ""
        
        # Brain components
        self._state_manager = StateManager()
        self._error_recovery = ErrorRecovery()
        self._system_map = SystemMap()
        self._flow_tracker = FeatureFlowTracker()
        self._decision_engine = DecisionEngine()
        self._adaptive_learner = AdaptiveLearner()
        
        # New blind spot components
        self._context_collector = ContextCollector()
        self._risk_assessor = RiskAssessor()
        self._oracle_engine = OracleEngine()
        self._coverage_model = CoverageModel()
        self._learning_loop = LearningLoop()
        
        # LLM Brain
        self._llm_brain = None
        
        # AgentLoop
        self._agent_loop = None

        # Metrics engine (initialized in _init_store)
        self._metrics = None
        self._exp_store = None

    def connect(self, adapter: BaseAdapter, target: str, **kwargs) -> bool:
        """Connect adapter to target."""
        self._adapter = adapter
        return adapter.connect(target, **kwargs)

    def _init_store(self):
        """Initialize KnowledgeGraphStore, ExperienceStore, MetricsEngine and create exploration path."""
        if self._store:
            return
        try:
            from src.storage.knowledge_graph_store import KnowledgeGraphStore
            from src.storage.experience_store import ExperienceStore
            from src.core.explorer.metrics_engine import MetricsEngine
            from datetime import datetime
            import random
            self._store = KnowledgeGraphStore(self._db_path)
            self._exp_store = ExperienceStore()
            self._metrics = MetricsEngine(self._exp_store, self._store)
            self._path_id = f"path_{datetime.now().strftime('%Y%m%d%H%M%S')}_{random.randint(1000,9999)}"
            self._store._conn.execute(
                "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, created_at) "
                "VALUES (?, ?, ?, ?, 'running', ?)",
                (self._path_id, self._current_url, self._current_url, "broad", datetime.now().isoformat())
            )
            self._store._conn.commit()
        except Exception as e:
            print(f"[ExplorerAgent] Store init failed: {e}")
    
    def _init_llm_brain(self):
        """初始化 LLM Brain"""
        try:
            # 创建 LLM 回调函数
            def llm_callback(prompt):
                # 使用 Midscene 的 VL 模型进行思考
                return self._adapter.query_page(prompt)
            
            self._llm_brain = LLMBrain(llm_callback=llm_callback)
            
            # 注册工具
            self._llm_brain.register_tool(Tool(
                name="click",
                description="点击页面元素",
                parameters={"text": "string"},
                callback=lambda x: self._adapter.act_planning(f"点击「{x}」按钮")
            ))
            self._llm_brain.register_tool(Tool(
                name="navigate",
                description="导航到指定 URL",
                parameters={"url": "string"},
                callback=lambda x: self._adapter.navigate(x)
            ))
            self._llm_brain.register_tool(Tool(
                name="scroll",
                description="滚动页面",
                parameters={},
                callback=lambda x: self._adapter.act_planning("向下滚动页面")
            ))
            
            print("[ExplorerAgent] LLM Brain initialized")
        except Exception as e:
            print(f"[ExplorerAgent] LLM Brain init failed: {e}")
            self._llm_brain = None

    def explore(self, target: str, requirements: dict = None,
                strategy: str = "broad", platform: str = "web",
                on_step=None) -> dict:
        """Run exploratory testing using MidsceneBridge.

        Args:
            on_step: Optional callback(step_data, results) called after each step.
                     For UI real-time updates.
        """
        if not self._adapter:
            raise RuntimeError("Not connected. Call connect() first.")

        import time
        from pathlib import Path

        self._current_url = target
        self._explore_start_time = time.time()
        self._platform = platform

        # 盲区1: 上下文采集
        print("[ExplorerAgent] 采集探索上下文...")
        exploration_context = self._context_collector.collect(target, requirements)
        context_issues = self._context_collector.validate()
        if context_issues:
            print(f"[ExplorerAgent] 上下文问题: {context_issues}")
        
        # 初始化 LLM Brain
        self._init_llm_brain()
        
        # 初始化 AgentLoop
        if self._llm_brain:
            self._agent_loop = AgentLoop(brain=self._llm_brain, adapter=self._adapter)
            print("[ExplorerAgent] AgentLoop initialized")

        # Initialize strategy with rule engine for experience injection
        from src.core.explorer.strategies import DeepStrategy, BroadStrategy, BoundaryStrategy
        rule_engine = None
        try:
            from src.storage.experience_store import ExperienceStore
            from src.core.explorer.rule_engine import RuleEngine
            exp_store = ExperienceStore()
            rule_engine = RuleEngine(exp_store, self._store, platform=platform)
        except Exception:
            pass

        strategy_map = {
            "deep": DeepStrategy(rule_engine=rule_engine),
            "broad": BroadStrategy(rule_engine=rule_engine),
            "boundary": BoundaryStrategy(rule_engine=rule_engine),
        }
        strat = strategy_map.get(strategy, BroadStrategy(rule_engine=rule_engine))

        results = {
            "pages_explored": [],
            "cases_generated": [],
            "gaps_found": [],
            "steps_taken": 0,
            "steps": [],
            "path_id": "",
            "context_summary": self._context_collector.get_summary(),
        }

        self._init_store()
        results["path_id"] = self._path_id

        # 如果 AgentLoop 可用，使用 AgentLoop 进行探索
        if self._agent_loop:
            print("[ExplorerAgent] 使用 AgentLoop 进行自主探索...")
            # 动态步数：基于 StopConditions 中的 max_steps
            max_iterations = self._stop.max_steps
            agent_results = self._agent_loop.run(target, max_iterations=max_iterations)
            
            # 将 AgentLoop 结果转换为 ExplorerAgent 格式
            results["steps_taken"] = agent_results.get("iterations", 0)
            results["steps"] = [
                {
                    "step": i + 1,
                    "action": a.get("action", ""),
                    "target": a.get("target", ""),
                    "success": a.get("success", False),
                    "page_url": a.get("result_url", ""),
                    "page_type": "",
                }
                for i, a in enumerate(agent_results.get("actions", []))
            ]
            
            # 记录探索步骤、页面和用例到数据库
            for i, action in enumerate(agent_results.get("actions", [])):
                # 确保action是字典格式
                if not isinstance(action, dict):
                    action = action.__dict__ if hasattr(action, '__dict__') else {}
                
                step_data = {
                    "step": i + 1,
                    "action": action.get("action", ""),
                    "target": action.get("target", ""),
                    "success": 1 if action.get("success") else 0,
                    "page_url": action.get("result_url", ""),
                    "page_type": "",
                }
                self._record_step(step_data, {"instruction": action.get("target", ""), "type": action.get("action", "")})
                
                # 记录页面到 page_nodes
                if action.get("success") and action.get("result_url"):
                    page_url = action.get("result_url", "")
                    page_type = "unknown"
                    key_elements = []
                    
                    # 尝试获取页面信息
                    try:
                        page_info = self._adapter.query_page("Return JSON with: page_type, key_elements")
                        
                        # 处理不同类型的响应
                        if isinstance(page_info, dict):
                            page_type = page_info.get("page_type", "unknown")
                            raw_elements = page_info.get("key_elements", [])
                            # 归一化: dict → list of values; str → single-item list
                            if isinstance(raw_elements, list):
                                # 归一化列表内每个元素: str → dict
                                key_elements = [
                                    el if isinstance(el, dict) else {"text": str(el), "type": "element"}
                                    for el in raw_elements
                                ]
                            elif isinstance(raw_elements, dict):
                                key_elements = [{"text": str(v), "type": "element"} for v in raw_elements.values()]
                            elif isinstance(raw_elements, str):
                                key_elements = [{"text": raw_elements, "type": "button"}]
                        elif isinstance(page_info, str):
                            # 尝试解析 JSON 字符串
                            try:
                                import json
                                parsed = json.loads(page_info)
                                if isinstance(parsed, dict):
                                    page_type = parsed.get("page_type", "unknown")
                                    raw_elements = parsed.get("key_elements", [])
                                    if isinstance(raw_elements, list):
                                        key_elements = [
                                            el if isinstance(el, dict) else {"text": str(el), "type": "element"}
                                            for el in raw_elements
                                        ]
                                    elif isinstance(raw_elements, dict):
                                        key_elements = [{"text": str(v), "type": "element"} for v in raw_elements.values()]
                                    elif isinstance(raw_elements, str):
                                        key_elements = [{"text": raw_elements, "type": "button"}]
                            except json.JSONDecodeError:
                                pass
                        
                        # 记录页面
                        if key_elements:
                            self._record_page(page_url, page_type, "", True, key_elements)
                            
                            # 生成用例
                            cases = self._case_designer.generate_from_elements(
                                page_url, page_type, "", key_elements, "broad"
                            )
                            for case in cases:
                                case["exploration_path"] = self._path_id
                                case["step_generated"] = i + 1
                                self._all_generated_cases.append(case)
                                self._save_single_case(case)
                                results["cases_generated"].append(case)
                    except Exception as e:
                        print(f"  [ExplorerAgent] 记录页面失败: {e}")
            
            # 完成路径
            self._finalize_path(results)
            self._extract_experience(results.get("path_id", ""))
            if self._metrics:
                self._metrics.record_exploration_metrics(results.get("path_id", ""))
                token_summary = self._metrics.get_token_summary()
                print(f"[ExplorerAgent] Token 用量: {token_summary['total_calls']} 次调用, "
                      f"~{token_summary['estimated_input_tokens']} input, "
                      f"~{token_summary['estimated_output_tokens']} output")
            self._generate_report(results.get("path_id", ""))
            
            self._adapter.disconnect()
            return results

        visited_urls = set()
        visited_texts = set()

        screenshots_dir = Path(self._db_path).parent / "screenshots"
        screenshots_dir.mkdir(exist_ok=True)

        while not self._is_complete():
            # Check if Bridge is still alive with retry
            bridge_healthy = False
            for retry in range(3):  # 最多重试 3 次
                try:
                    health = self._adapter._bridge.health() if self._adapter._bridge else {}
                    if health.get("ok"):
                        bridge_healthy = True
                        break
                    else:
                        print(f"[ExplorerAgent] Bridge not responding, retry {retry+1}/3...")
                        time.sleep(2)  # 等待 2 秒后重试
                except Exception as e:
                    print(f"[ExplorerAgent] Bridge health check failed: {e}, retry {retry+1}/3...")
                    time.sleep(2)
            
            if not bridge_healthy:
                print("[ExplorerAgent] Bridge unhealthy after 3 retries, attempting restart...")
                try:
                    # 尝试重启 Bridge
                    if self._adapter._bridge:
                        self._adapter._bridge.stop()
                        time.sleep(2)
                        self._adapter._bridge.start()
                        time.sleep(3)
                        # 重新初始化 Bridge
                        self._adapter._bridge.launch(
                            headless=True,
                            viewport={'width': 1920, 'height': 1080},
                        )
                        time.sleep(3)
                        # 再次检查
                        health = self._adapter._bridge.health()
                        if not health.get("ok"):
                            print("[ExplorerAgent] Bridge restart failed, stopping exploration")
                            break
                        print("[ExplorerAgent] Bridge restarted successfully")
                except Exception as e:
                    print(f"[ExplorerAgent] Bridge restart failed: {e}")
                    break

            step_data = {
                "step": self._step_count + 1,
                "timestamp": time.time(),
                "action": None,
                "target": None,
                "success": False,
                "page_url": "",
                "page_type": "",
                "screenshot_path": "",
                "cases_this_step": 0,
            }

            # Step 1: Screenshot (for exploration tree record)
            screenshot = b""
            try:
                screenshot = self._adapter.screenshot()
                screenshot_path = screenshots_dir / f"step_{self._step_count + 1}.png"
                with open(screenshot_path, "wb") as f:
                    f.write(screenshot)
                step_data["screenshot_path"] = str(screenshot_path)
            except Exception as e:
                print(f"[ExplorerAgent] Screenshot failed: {e}")

            # Step 2: Page understanding via Midscene aiQuery (with cache)
            page_info = {}
            url = self._adapter.get_page_info().get("url", self._current_url)
            query = "Return JSON with: page_type (list/form/detail/home/tab), page_summary (one sentence in Chinese), key_elements: array of {text, type}"
            
            # 尝试从缓存获取
            cached_result = vl_cache.get(url, query)
            if cached_result:
                page_info = cached_result
                print(f"[ExplorerAgent] Cache hit for {url[:50]}...")
            else:
                try:
                    page_info = self._adapter.query_page(query)
                    if self._metrics:
                        self._metrics.record_vl_call("query_page")
                    # 归一化: 字符串 → 尝试解析 JSON
                    if isinstance(page_info, str):
                        try:
                            import json as _json
                            page_info = _json.loads(page_info)
                        except (ValueError, TypeError):
                            # JSON 解析失败，从自然语言中提取基本信息
                            page_info = {
                                "page_type": "unknown",
                                "page_summary": page_info[:200],
                                "key_elements": [],
                            }
                    if not isinstance(page_info, dict):
                        page_info = {}
                    # 缓存结果
                    vl_cache.set(url, query, page_info)
                except Exception as e:
                    print(f"[ExplorerAgent] query_page failed: {e}")

            page_type = page_info.get("page_type", "unknown")
            page_summary = page_info.get("page_summary", "")
            _raw_elements = page_info.get("key_elements", [])
            # 归一化: dict → list of values; str → single-item list
            if isinstance(_raw_elements, list):
                key_elements = [
                    el if isinstance(el, dict) else {"text": str(el), "type": "element"}
                    for el in _raw_elements
                ]
            elif isinstance(_raw_elements, dict):
                key_elements = [{"text": str(v), "type": "element"} for v in _raw_elements.values()]
            elif isinstance(_raw_elements, str):
                key_elements = [{"text": _raw_elements, "type": "button"}]
            else:
                key_elements = []

            # Step 3: Record page in exploration tree
            url = self._adapter.get_page_info().get("url", self._current_url)
            self._current_url = url
            step_data["page_url"] = url
            step_data["page_type"] = page_type

            page_key = f"{url}|{page_type}"
            is_new = page_key not in self._discovered_pages
            self._discovered_pages[page_key] = {
                "url": url,
                "page_type": page_type,
                "title": page_summary[:100] if page_summary else "",
                "elements": key_elements,
                "visited": True,
                "depth": self._step_count,
            }

            visited_urls.add(url)
            self._state_manager.record_visit(url)
            self._system_map.update_from_page({"url": url, "page_type": page_type})
            
            # 标记当前模块为已探索（该模块的所有页面都被访问过）
            current_module = self._system_map.classify_url(url).name
            if current_module in self._system_map.modules:
                # 检查该模块的所有页面是否都被访问过
                module_pages = self._system_map.modules[current_module].pages
                all_visited = all(page in visited_urls for page in module_pages)
                if all_visited:
                    self._system_map.mark_module_explored(current_module)
            
            self._record_page(url, page_type, page_summary, is_new, key_elements)

            # Step 3b: Record navigation edge if URL changed
            if self._last_page_url and self._last_page_url != url:
                self._record_edge(self._last_page_url, url, step_data.get("action", "navigate"))
            self._last_page_url = url

            # Step 4: Saturation check
            if not is_new:
                self._consecutive_no_new += 1
            else:
                self._consecutive_no_new = 0

            # Step 5: Generate test cases (每次操作后都尝试生成)
            if key_elements:
                cases = self._case_designer.generate_from_elements(
                    url, page_type, page_summary, key_elements, strategy
                )
                # 只保留新用例（避免重复）
                new_cases = [c for c in cases 
                           if not any(existing.get("name") == c.get("name") 
                                     for existing in results["cases_generated"])]
                for case in new_cases:
                    case["exploration_path"] = self._path_id
                    case["step_generated"] = self._step_count + 1
                    self._all_generated_cases.append(case)
                    self._save_single_case(case)
                    step_data["cases_this_step"] += 1
                results["cases_generated"].extend(new_cases)

            # Step 6: Strategy-driven action (AI planning)
            # Build DecisionContext for DecisionEngine
            current_flow = self._flow_tracker.get_current_flow()
            unclicked_buttons = [elem.get("text", "") for elem in key_elements 
                                if elem.get("type") in ["button", "link"] 
                                and elem.get("text", "") not in visited_texts]
            has_back_button = any(elem.get("text", "").find("后退") >= 0 or 
                                 elem.get("text", "").find("返回") >= 0 
                                 for elem in key_elements)
            
            context = DecisionContext(
                current_flow_id=current_flow.flow_id if current_flow else None,
                key_elements=key_elements,
                unexplored_modules=[m.name for m in self._system_map.get_unexplored_modules()],
                unclicked_buttons=unclicked_buttons,
                has_back_button=has_back_button,
                consecutive_no_new=self._consecutive_no_new
            )
            
            # Use LLM Brain or DecisionEngine
            if self._llm_brain:
                # 使用 LLM Brain 进行决策
                brain_context = BrainContext(
                    current_url=url,
                    page_type=page_type,
                    page_summary=page_summary,
                    key_elements=key_elements,
                    history=self._action_history[-5:],
                    tools=list(self._llm_brain._tools.values())
                )
                instruction = self._llm_brain.decide(brain_context)
            else:
                # 降级到 DecisionEngine
                instruction = self._decision_engine.decide(context)
            
            # 如果没有指令，使用默认指令
            if not instruction:
                instruction = "向下滚动页面查看更多内容"
            
            if instruction:
                # Deduplicate: skip if same instruction repeated on SAME page within last 2 steps
                if instruction in self._recent_instructions[-2:] and url == self._last_instruction_url:
                    self._consecutive_no_new += 1
                    self._step_count += 1
                    results["steps_taken"] = self._step_count
                    step_data["action"] = "skipped"
                    step_data["target"] = f"duplicate: {instruction[:60]}"
                    results["steps"].append(step_data)
                    # 记录跳过的步骤到数据库
                    self._record_step(step_data, {"instruction": instruction, "type": "skipped"})
                    continue

                self._recent_instructions.append(instruction)
                self._last_instruction_url = url
                if len(self._recent_instructions) > self._max_recent_instructions:
                    self._recent_instructions.pop(0)

                step_data["action"] = "aiAct"
                step_data["target"] = instruction[:80]

                # Record pre-action URL for rollback
                pre_action_url = url

                try:
                    result = self._adapter.act_planning(instruction)
                    if self._metrics:
                        self._metrics.record_vl_call("act_planning")
                    success = not result.get("error")
                except Exception as e:
                    print(f"[ExplorerAgent] act_planning failed: {e}")
                    success = False
                    result = {"error": str(e)}

                # Fallback: if failed, try a simpler instruction
                if not success:
                    fallbacks = [
                        "向下滚动页面查看更多内容",
                        "点击页面上最显眼的可交互元素",
                        "点击浏览器后退按钮",
                    ]
                    for fb in fallbacks:
                        if fb in instruction:
                            continue
                        try:
                            fb_result = self._adapter.act_planning(fb)
                            if not fb_result.get("error"):
                                success = True
                                result = fb_result
                                step_data["target"] = f"fallback: {fb[:60]}"
                                print(f"[ExplorerAgent] Fallback succeeded: {fb[:40]}")
                                break
                        except Exception:
                            pass

                step_data["success"] = success
                self._action_history.append({"instruction": instruction, "success": success})
                self._record_step(step_data, {"instruction": instruction, "type": "aiAct"})
                
                # Construct ActionFeedback
                import time as _time
                feedback = ActionFeedback(
                    action_id=f"act_{self._step_count}",
                    instruction=instruction,
                    success=success,
                    error_type=result.get("error_type") if not success else None,
                    page_url=pre_action_url,
                    result_url=self._adapter.get_page_info().get("url", self._current_url) if success else None,
                    duration_ms=int((_time.time() - step_data["timestamp"]) * 1000),
                    timestamp=step_data["timestamp"]
                )
                # Record in StateManager
                if success and feedback.result_url:
                    self._state_manager.record_visit(feedback.result_url)
                
                # Flow tracking
                if success:
                    # 检查是否结束当前 Flow
                    end_keywords = ["提交", "保存", "关闭", "取消", "返回"]
                    if self._flow_tracker.get_current_flow() and any(kw in instruction for kw in end_keywords):
                        self._flow_tracker.end_flow(
                            self._flow_tracker.get_current_flow().flow_id,
                            success=True
                        )
                    # 检查是否开始新 Flow（点击按钮后 URL 变化）
                    elif feedback.result_url and feedback.result_url != pre_action_url:
                        # 检查是否有触发关键词
                        start_keywords = ["创建", "编辑", "删除", "新增", "添加", "查看", "详情"]
                        if any(kw in instruction for kw in start_keywords):
                            module = self._system_map.classify_url(pre_action_url).name
                            self._flow_tracker.start_flow(instruction, pre_action_url, module)
                    # 记录 Flow 步骤
                    if self._flow_tracker.get_current_flow():
                        from src.core.explorer.feature_flow_tracker import ActionRecord
                        record = ActionRecord(
                            action_id=feedback.action_id,
                            instruction=instruction,
                            success=success,
                            page_url=pre_action_url,
                            result_url=feedback.result_url
                        )
                        self._flow_tracker.get_current_flow().steps.append(record)
                
                # Record in AdaptiveLearner
                self._adaptive_learner.record_action_result(feedback)
                
                # 盲区3: Oracle 判断
                observation = ActionObservation(
                    action=instruction,
                    before_state={"url": pre_action_url, "page_type": page_type},
                    after_state={"url": feedback.result_url or pre_action_url, "page_type": page_type},
                    success=success,
                    error_message=result.get("error", "") if not success else ""
                )
                oracle_results = self._oracle_engine.judge(observation)
                oracle_consensus = self._oracle_engine.get_consensus(oracle_results)
                step_data["oracle_consensus"] = oracle_consensus["consensus"]
                
                # 如果 Oracle 判定失败，记录缺陷
                if oracle_consensus["consensus"] == "majority_fail":
                    results["gaps_found"].append({
                        "fingerprint": f"{url}:oracle:{instruction}",
                        "category": "oracle_failure",
                        "description": f"Oracle 判定失败: {oracle_consensus}",
                        "page_url": url,
                        "instruction": instruction,
                        "screenshot_path": step_data.get("screenshot_path", ""),
                    })
                
                # 盲区4: 螺旋式学习循环
                learning_result = self._learning_loop.iterate({
                    "page_info": {"url": url, "page_type": page_type, "key_elements": key_elements},
                    "observation": {
                        "page_changed": feedback.result_url != pre_action_url if feedback.result_url else False,
                        "new_elements": [],
                        "error_occurred": not success,
                    },
                    "instruction": instruction,
                    "success": success,
                    "oracle_results": [{"passed": r.passed, "type": r.oracle_type.value} for r in oracle_results],
                })
                step_data["learning_insights"] = learning_result.get("insights", [])
                step_data["learning_adjustments"] = learning_result.get("adjustments", [])

                if success:
                    self._consecutive_no_new = 0
                    self._last_good_url = pre_action_url

                    # Step 6b: Display defect detection via aiAssert
                    defect = self._check_display_defect()
                    if defect:
                        step_data["defect"] = defect
                        results["gaps_found"].append({
                            "fingerprint": f"{url}:display:{defect}",
                            "category": "display_defect",
                            "description": defect,
                            "screenshot_path": step_data.get("screenshot_path", ""),
                            "page_url": url,
                        })
                else:
                    # Step 6c: Rollback to last known good state
                    self._consecutive_no_new += 1
                    if self._last_good_url and self._last_good_url != url:
                        print(f"[ExplorerAgent] Rolling back to {self._last_good_url}")
                        try:
                            self._adapter.act_planning(f"导航到 {self._last_good_url}")
                        except Exception:
                            try:
                                self._adapter.navigate(self._last_good_url)
                            except Exception:
                                pass

            self._step_count += 1
            results["steps_taken"] = self._step_count
            results["steps"].append(step_data)

            if on_step:
                try:
                    on_step(step_data, results)
                except Exception:
                    pass

        self._finalize_path(results)

        # Extract experience from this exploration
        self._extract_experience(results.get("path_id", ""))
        if self._metrics:
            self._metrics.record_exploration_metrics(results.get("path_id", ""))
            token_summary = self._metrics.get_token_summary()
            print(f"[ExplorerAgent] Token 用量: {token_summary['total_calls']} 次调用, "
                  f"~{token_summary['estimated_input_tokens']} input, "
                  f"~{token_summary['estimated_output_tokens']} output")

        # Generate exploration report
        self._generate_report(results.get("path_id", ""))

        self._adapter.disconnect()

        return results

    def _is_complete(self) -> bool:
        """Check if exploration should stop. Three gates: steps / saturation / wall clock."""
        if self._step_count >= self._stop.max_steps:
            return True
        if self._consecutive_no_new >= self._stop.saturation_steps:
            return True
        import time
        if time.time() - self._explore_start_time >= self._stop.max_wall_clock_sec:
            return True
        return False

    def _check_display_defect(self) -> str | None:
        """Run aiAssert to detect display defects after an action. Returns defect description or None."""
        try:
            self._adapter.assert_page(
                "页面正常显示，没有白屏、空白区域、报错弹窗、布局错位或元素重叠。"
                "如果有异常，说明具体问题。如果没有异常，回答'正常'。"
            )
            if self._metrics:
                self._metrics.record_vl_call("assert_page")
            return None
        except Exception as e:
            err = str(e)
            if "正常" not in err and len(err) > 5:
                return err[:200]
            return None

    def get_exploration_tree(self) -> dict:
        """Return the exploration tree for visualization."""
        return {
            "pages": list(self._discovered_pages.values()),
            "path_id": self._path_id,
            "total_pages": len(self._discovered_pages),
            "visited_pages": sum(1 for p in self._discovered_pages.values() if p.get("visited")),
            "cases_generated": len(self._all_generated_cases),
        }

    def _save_single_case(self, case: dict):
        """Save one test case to database."""
        if not self._store:
            return
        try:
            import json
            self._store.add_test_case(
                name=case.get("name", ""),
                priority=case.get("priority", "P2"),
                source="exploration",
                steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                exploration_path=case.get("exploration_path", ""),
                page_url=case.get("page_url", ""),
            )
        except Exception as e:
            print(f"[ExplorerAgent] Save case failed: {e}")

    def _finalize_path(self, results: dict):
        """Finalize exploration path with summary stats and persist defects."""
        if not self._store:
            return
        try:
            visited = sum(1 for p in self._discovered_pages.values() if p.get("visited"))
            total = len(self._discovered_pages)
            coverage = (visited / total * 100) if total > 0 else 0
            self._store.finish_path(self._path_id, {
                "status": "completed",
                "step_count": results.get("steps_taken", 0),
                "pages_discovered": total,
                "pages_deep_explored": visited,
                "cases_generated": len(results.get("cases_generated", [])),
                "coverage_pct": coverage,
            })

            # Persist defects to bugs table
            gaps = results.get("gaps_found", [])
            for gap in gaps:
                try:
                    # 构建丰富的缺陷描述，包含复现步骤和上下文
                    desc_parts = [gap.get("description", "显示缺陷")]
                    if gap.get("page_url"):
                        desc_parts.append(f"页面: {gap['page_url']}")
                    if gap.get("category"):
                        desc_parts.append(f"类型: {gap['category']}")
                    if gap.get("instruction"):
                        desc_parts.append(f"触发操作: {gap['instruction']}")
                    if gap.get("screenshot_path"):
                        desc_parts.append(f"截图: {gap['screenshot_path']}")
                    # 附加最近 3 步操作记录作为复现步骤
                    recent_steps = results.get("steps", [])[-3:]
                    if recent_steps:
                        step_lines = []
                        for s in recent_steps:
                            act = s.get("action", "")
                            tgt = s.get("target", s.get("element_text", ""))
                            ok = "✓" if s.get("success") else "✗"
                            step_lines.append(f"  {ok} {act} → {tgt}")
                        desc_parts.append("最近操作:\n" + "\n".join(step_lines))

                    self._store.add_bug(
                        title=gap.get("description", "显示缺陷")[:100],
                        severity="P2",
                        page_url=gap.get("page_url", ""),
                        description="\n".join(desc_parts),
                    )
                except Exception:
                    pass

        except Exception as e:
            print(f"[ExplorerAgent] Finalize path failed: {e}")

    def _extract_experience(self, path_id: str):
        """Post-exploration: extract rules, patterns, and metrics."""
        if not path_id:
            return
        try:
            from src.storage.experience_store import ExperienceStore
            from src.core.explorer.rule_engine import RuleEngine
            from src.core.explorer.experience_extractor import ExperienceExtractor

            exp_store = ExperienceStore()
            rule_engine = RuleEngine(exp_store, self._store, platform=self._platform)
            extractor = ExperienceExtractor(rule_engine, exp_store, self._store)
            result = extractor.analyze_path(path_id)
            if result:
                print(f"[ExplorerAgent] Experience: {result['rules_extracted']} rules, "
                      f"quality={result['quality_score']:.2f}")
            exp_store.close()
        except Exception as e:
            print(f"[ExplorerAgent] Experience extraction failed: {e}")

    def _generate_report(self, path_id: str):
        """Generate Markdown exploration report."""
        if not path_id:
            return
        try:
            from src.storage.experience_store import ExperienceStore
            from src.core.explorer.report_generator import ReportGenerator

            exp_store = ExperienceStore()
            gen = ReportGenerator(exp_store, self._store)
            report_path = gen.generate_and_save(path_id)
            if report_path:
                print(f"[ExplorerAgent] Report: {report_path}")
            exp_store.close()
        except Exception as e:
            print(f"[ExplorerAgent] Report generation failed: {e}")

    def _record_page(self, url, page_type, summary, is_new, elements=None):
        """Record page node in knowledge graph with interactive elements."""
        if not self._store:
            return
        try:
            import json
            import traceback as _tb
            # 归一化 page_type: dict → str, 非 str → "unknown"
            if not isinstance(page_type, str):
                page_type = str(page_type) if page_type else "unknown"
            # 归一化: 确保 elements 是 list
            if isinstance(elements, dict):
                elements = [{"text": str(v), "type": "element"} for v in elements.values()]
            elif isinstance(elements, str):
                elements = [{"text": elements, "type": "button"}]
            elif not isinstance(elements, list):
                elements = []
            # 安全检查: 确保列表内每个元素都是 dict
            safe_elements = []
            for el in elements:
                if isinstance(el, dict):
                    safe_elements.append(el)
                elif isinstance(el, str):
                    safe_elements.append({"text": el, "type": "element"})
            elements = safe_elements
            elements_json = json.dumps(elements, ensure_ascii=False)
            self._store.upsert_page_node(
                url=url, page_type=page_type,
                title=(summary or "")[:200],
                elements_json=elements_json[:2000],
                depth=self._step_count,
            )
        except Exception as e:
            import traceback as _tb
            print(f"[ExplorerAgent] 记录页面失败: {e}")
            _tb.print_exc()

    def _record_step(self, step_data, action):
        """Record exploration step in path."""
        if not self._store:
            return
        try:
            import traceback as _tb
            # 归一化: 确保 action 是 dict
            if isinstance(action, str):
                action = {"type": "unknown", "instruction": action}
            elif not isinstance(action, dict):
                action = {"type": "unknown", "instruction": str(action)}
            action_type = action.get("type", action.get("instruction", "aiAct")[:20] if action.get("instruction") else "")
            self._store.record_step(self._path_id, {
                "step_number": step_data.get("step", 0) if isinstance(step_data, dict) else 0,
                "from_url": self._current_url,
                "to_url": step_data.get("page_url", "") if isinstance(step_data, dict) else "",
                "from_page_type": step_data.get("page_type", "") if isinstance(step_data, dict) else "",
                "to_page_type": "",
                "action": action_type,
                "element_text": action.get("target", action.get("instruction", "")[:50]),
                "element_type": "",
                "success": 1 if (isinstance(step_data, dict) and step_data.get("success")) else 0,
                "screenshot_path": step_data.get("screenshot_path", "") if isinstance(step_data, dict) else "",
            })
        except Exception as e:
            import traceback as _tb
            print(f"[ExplorerAgent] 记录步骤失败: {e}")
            _tb.print_exc()

    def _record_edge(self, from_url: str, to_url: str, trigger: str = ""):
        """Record navigation edge between two pages."""
        if not self._store or not from_url or not to_url:
            return
        try:
            self._store.add_navigation_edge(from_url, to_url, trigger)
        except Exception:
            pass

    def _save_cases_to_db(self, cases: list[dict], target: str):
        """Save generated cases to database (legacy, kept for compatibility)."""
        pass  # Cases are now saved incrementally
