"""Phase 0 - Test Case data model and Excel storage"""
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime, timezone
import json


@dataclass
class TestStep:
    """A single test step with self-contained execution metadata.

    Design principle: whoever is closest to the information source
    (AI generation / human author) provides the locator details once,
    so the execution engine can act on them directly without guessing.
    """

    step: int
    action: str          # Natural language: "点击登录按钮"
    data: str = ""       # Test data: "admin / 123456"
    expected: str = ""   # Step-level expected result

    # ── Element identification ──
    selector_hint: str = ""       # Human-readable element name for POKB binding
    primary_selector: str = ""    # CSS/XPath: "button:has-text('登录')"
    fallback_selectors: str = ""  # JSON array string: '["[aria-label=登录]", ...]'
    element_type: str = ""        # button | input | select | link | text | checkbox | file | ...

    # ── Action semantics ──
    action_type: str = ""         # click | fill | select | navigate | wait | scroll |
                                  # upload | press | check | uncheck | assert_visible |
                                  # assert_text | assert_value | hover |
                                  # api_call | assert_status | assert_body
                                  # (empty → auto-detect from action text)

    # ── API execution fields (action_type="api_call" 时使用) ──
    api_method: str = ""           # GET/POST/PUT/DELETE/PATCH
    api_url: str = ""              # 相对路径（基于 base_url）或完整 URL
    api_headers: str = ""          # JSON 字符串: {"Content-Type": "application/json"}
    api_body: str = ""             # JSON 字符串，支持 {{variable}} 模板
    api_query_params: str = ""     # JSON 字符串: {"key": "value"}
    api_expected_status: int = 0   # 期望 HTTP 状态码（0 = 任意 2xx）
    api_expected_body: str = ""    # 响应体子串或 JSONPath 断言
    api_extract: str = ""          # JSON: {"var_name": "$.data.id"} 提取变量供后续步骤


@dataclass
class TestCase:
    """Test case with 8 core fields."""
    sub_function: str                     # 子功能
    test_item: str                        # 测试项
    priority: str                         # P0/P1/P2/P3
    preconditions: str                    # 前置条件
    test_steps: list[TestStep] = field(default_factory=list)  # 测试步骤及数据
    expected_result: str = ""             # 预期结果
    actual_result: str = ""               # 实际测试结果 (回填)
    case_id: str = ""                     # 用例编号 (auto-generated if empty)

    # Extended fields
    module_path: str = ""
    case_type: str = "功能测试"
    exec_method: str = "自动"
    tags: str = ""
    requirement_id: str = ""
    requirement_doc: str = ""
    status: str = "启用"
    source_type: str = "手工录入"
    source_file: str = ""
    created_by: str = ""
    created_at: str = ""
    updated_at: str = ""
    reviewed_by: str = ""
    review_status: str = "待评审"
    review_comment: str = ""
    last_exec_at: str = ""
    last_exec_env: str = ""
    exec_count: int = 0
    pass_count: int = 0
    fail_count: int = 0
    version: str = "v1.0"
    remark: str = ""
    scenario_type: str = ""  # positive|negative|boundary|state_transition
    target_url: str = ""  # 测试目标地址，为空时使用全局配置
    exec_mode: str = "dom"           # dom | visual | api (执行驱动模式)
    midscene_cache_id: str = ""      # 对应 Midscene 缓存文件标识

    # ── API 测试字段 (exec_mode="api" 时使用) ──
    api_base_url: str = ""           # API 基地址覆盖（如 http://192.0.2.10:8080）
    api_auth_token: str = ""         # JWT 或 API Key

    def to_dict(self) -> dict:
        return {
            'case_id': self.case_id,
            'sub_function': self.sub_function,
            'test_item': self.test_item,
            'priority': self.priority,
            'preconditions': self.preconditions,
            'test_steps': json.dumps(
                [{'step': s.step, 'action': s.action, 'data': s.data,
                  'expected': s.expected, 'selector_hint': s.selector_hint,
                  'primary_selector': s.primary_selector,
                  'fallback_selectors': s.fallback_selectors,
                  'element_type': s.element_type,
                  'action_type': s.action_type,
                  'api_method': s.api_method,
                  'api_url': s.api_url,
                  'api_headers': s.api_headers,
                  'api_body': s.api_body,
                  'api_query_params': s.api_query_params,
                  'api_expected_status': s.api_expected_status,
                  'api_expected_body': s.api_expected_body,
                  'api_extract': s.api_extract}
                 for s in self.test_steps],
                ensure_ascii=False
            ),
            'expected_result': self.expected_result,
            'actual_result': self.actual_result,
            'module_path': self.module_path,
            'case_type': self.case_type,
            'exec_method': self.exec_method,
            'tags': self.tags,
            'requirement_id': self.requirement_id,
            'requirement_doc': self.requirement_doc,
            'status': self.status,
            'source_type': self.source_type,
            'source_file': self.source_file,
            'created_by': self.created_by,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'reviewed_by': self.reviewed_by,
            'review_status': self.review_status,
            'review_comment': self.review_comment,
            'last_exec_at': self.last_exec_at,
            'last_exec_env': self.last_exec_env,
            'exec_count': self.exec_count,
            'pass_count': self.pass_count,
            'fail_count': self.fail_count,
            'version': self.version,
            'remark': self.remark,
            'scenario_type': self.scenario_type,
            'target_url': self.target_url,
            'exec_mode': self.exec_mode,
            'midscene_cache_id': self.midscene_cache_id,
            'api_base_url': self.api_base_url,
            'api_auth_token': self.api_auth_token,
        }

    @classmethod
    def from_dict(cls, d: dict) -> 'TestCase':
        steps_data = json.loads(d.get('test_steps', '[]'))
        steps = [TestStep(
            step=s.get('step', i+1),
            action=s.get('action', ''),
            data=s.get('data', ''),
            expected=s.get('expected', ''),
            selector_hint=s.get('selector_hint', ''),
            primary_selector=s.get('primary_selector', ''),
            fallback_selectors=s.get('fallback_selectors', ''),
            element_type=s.get('element_type', ''),
            action_type=s.get('action_type', ''),
            api_method=s.get('api_method', ''),
            api_url=s.get('api_url', ''),
            api_headers=s.get('api_headers', ''),
            api_body=s.get('api_body', ''),
            api_query_params=s.get('api_query_params', ''),
            api_expected_status=s.get('api_expected_status', 0),
            api_expected_body=s.get('api_expected_body', ''),
            api_extract=s.get('api_extract', ''),
        ) for i, s in enumerate(steps_data)]

        return cls(
            case_id=d.get('case_id', ''),
            sub_function=d.get('sub_function', ''),
            test_item=d.get('test_item', ''),
            priority=d.get('priority', 'P2'),
            preconditions=d.get('preconditions', ''),
            test_steps=steps,
            expected_result=d.get('expected_result', ''),
            actual_result=d.get('actual_result', ''),
            module_path=d.get('module_path', ''),
            case_type=d.get('case_type', '功能测试'),
            exec_method=d.get('exec_method', '自动'),
            tags=d.get('tags', ''),
            requirement_id=d.get('requirement_id', ''),
            requirement_doc=d.get('requirement_doc', ''),
            status=d.get('status', '启用'),
            source_type=d.get('source_type', '手工录入'),
            source_file=d.get('source_file', ''),
            created_by=d.get('created_by', ''),
            created_at=d.get('created_at', ''),
            updated_at=d.get('updated_at', ''),
            reviewed_by=d.get('reviewed_by', ''),
            review_status=d.get('review_status', '待评审'),
            review_comment=d.get('review_comment', ''),
            last_exec_at=d.get('last_exec_at', ''),
            last_exec_env=d.get('last_exec_env', ''),
            exec_count=d.get('exec_count', 0),
            pass_count=d.get('pass_count', 0),
            fail_count=d.get('fail_count', 0),
            version=d.get('version', 'v1.0'),
            remark=d.get('remark', ''),
            scenario_type=d.get('scenario_type', ''),
            target_url=d.get('target_url', ''),
            exec_mode=d.get('exec_mode', 'dom'),
            midscene_cache_id=d.get('midscene_cache_id', ''),
            api_base_url=d.get('api_base_url', ''),
            api_auth_token=d.get('api_auth_token', ''),
        )


@dataclass
class StepResult:
    """Result of executing a single step."""
    step: int
    result: str       # '通过' | '失败' | '跳过'
    screenshot: str = ""
    duration_ms: int = 0
    error: str = ""


@dataclass
class ExecutionResult:
    """Result of executing a whole test case."""
    case_id: str
    result: str        # '通过' | '失败' | '阻塞' | '错误'
    step_results: list[StepResult] = field(default_factory=list)
    fail_reason: str = ""
    fail_screenshot: str = ""
    duration_ms: int = 0
    self_heal_events: int = 0  # How many times self-healing was triggered
    runner_used: str = ""      # Which runner was used: "pokb" | "midscene"
    actual_result: str = ""    # 实际测试结果文本（回填到 TestCase.actual_result）
    midscene_stats: dict | None = None  # Midscene 执行统计（AI 调用次数、缓存命中等）
