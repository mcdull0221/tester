"""Generate platform test cases from usage guide + POKB elements.

Reads platform usage guide sections and POKB-registered elements to create
well-structured test cases with proper selectors for each of the 13 pages.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.storage.case_model import TestCase, TestStep
from src.storage.case_store import CaseStore
from src.drivers.pokb import PageObjectKB

# Project name prefix for hierarchical module paths (/ 分割父子层级)
PROJECT = "智能体自动化测试平台"


# ── Helper: find POKB selectors for an element ──────────────

def _sel(page_key: str, element_text: str, pokb_entries: dict) -> dict:
    """Look up selector info from POKB entries for a given page and element text match."""
    entries = pokb_entries.get(page_key, [])
    for e in entries:
        name = e.get("element_name", "")
        if element_text in name:
            fb_raw = e.get("fallback_selectors", "[]")
            import json as _json
            try:
                fb = _json.loads(fb_raw) if isinstance(fb_raw, str) else fb_raw
            except (TypeError, _json.JSONDecodeError):
                fb = []
            return {
                "primary_selector": e.get("primary_selector", ""),
                "fallback_selectors": fb if isinstance(fb, list) else [],
                "element_type": e.get("element_type", "button"),
            }
    return {"primary_selector": "", "fallback_selectors": [], "element_type": "other"}


def _step(n: int, action: str, data: str, expected: str, sel_info: dict,
          action_type: str = "click", hint: str = "") -> dict:
    """Build a step dict with locator metadata."""
    fb = sel_info.get("fallback_selectors", [])
    import json as _json
    return {
        "step": n, "action": action, "data": data, "expected": expected,
        "selector_hint": hint or action,
        "primary_selector": sel_info.get("primary_selector", ""),
        "fallback_selectors": _json.dumps(fb, ensure_ascii=False) if fb else "",
        "element_type": sel_info.get("element_type", "other"),
        "action_type": action_type,
    }


def _nav_step(n: int, action: str, page_path: str, expected: str) -> dict:
    """Create a navigation step (no DOM selector, just URL)."""
    return {
        "step": n, "action": action, "data": page_path, "expected": expected,
        "selector_hint": "", "primary_selector": "", "fallback_selectors": "",
        "element_type": "", "action_type": "navigate",
    }


# ── Generate cases per module ───────────────────────────────

def generate_dashboard_cases(pokb: dict) -> list[dict]:
    """仪表板 — KPI display, quick nav, charts, lists."""
    pk = "/dashboard"
    cases = []

    # Case 1: KPI cards display
    cases.append({
        "sub_function": "仪表板-KPI总览",
        "test_item": "验证页面加载后4个KPI指标卡片正确显示",
        "priority": "P0",
        "preconditions": "平台已启动，数据库中有测试数据",
        "test_steps": [
            _nav_step(1, "打开仪表板页面", pk, "页面加载完成，显示仪表板标题"),
            {
                "step": 2, "action": "等待页面渲染完成", "data": "", "expected": "4个KPI卡片可见：总用例数、30天通过率、未关闭缺陷、总计划数",
                "selector_hint": "", "primary_selector": "", "fallback_selectors": "",
                "element_type": "", "action_type": "wait",
            },
            {
                "step": 3, "action": "验证KPI卡片内容", "data": "", "expected": "每个卡片包含数值和标签描述",
                "selector_hint": "KPI指标卡片", "primary_selector": "[data-testid='stMetric']",
                "fallback_selectors": '["[data-testid=\"stMetricLabel\"]", ".stMetric"]',
                "element_type": "text", "action_type": "assert_visible",
            },
        ],
        "expected_result": "4个KPI卡片正确展示数值和标签",
        "module_path": f"{PROJECT}/仪表板/KPI总览",
    })

    # Case 2: Quick navigation buttons
    refresh = _sel(pk, "刷新数据", pokb)
    cases.append({
        "sub_function": "仪表板-快捷导航",
        "test_item": "验证快捷导航按钮可点击并跳转到对应页面",
        "priority": "P1",
        "preconditions": "平台已启动",
        "test_steps": [
            _nav_step(1, "打开仪表板页面", pk, "页面加载完成"),
            _step(2, "点击刷新数据按钮", "", "KPI数据刷新", refresh, "click", "刷新数据按钮"),
            {
                "step": 3, "action": "验证快捷导航按钮可见", "data": "", "expected": "4个快捷按钮可见：用例管理、执行测试、缺陷追踪、测试计划",
                "selector_hint": "快捷导航按钮组",
                "primary_selector": "button:has-text('📋 用例管理')",
                "fallback_selectors": '["button:has-text(\"用例管理\")"]',
                "element_type": "button", "action_type": "assert_visible",
            },
        ],
        "expected_result": "所有快捷按钮可见，刷新功能正常",
        "module_path": f"{PROJECT}/仪表板/快捷导航",
    })

    # Case 3: Recent defects list
    cases.append({
        "sub_function": "仪表板-近期列表",
        "test_item": "验证近期缺陷列表正确展示",
        "priority": "P2",
        "preconditions": "数据库中存在缺陷记录",
        "test_steps": [
            _nav_step(1, "打开仪表板页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "滚动到近期缺陷区域", "data": "", "expected": "显示近期缺陷列表标题",
                "selector_hint": "", "primary_selector": "", "fallback_selectors": "",
                "element_type": "", "action_type": "scroll",
            },
            {
                "step": 3, "action": "验证缺陷列表", "data": "", "expected": "列表中每条缺陷包含bug_id、标题、严重度、状态",
                "selector_hint": "近期缺陷列表",
                "primary_selector": "[data-testid='stDataFrame']",
                "fallback_selectors": '["table", ".stDataFrame"]',
                "element_type": "other", "action_type": "assert_visible",
            },
        ],
        "expected_result": "近期缺陷列表正确展示缺陷信息",
        "module_path": f"{PROJECT}/仪表板/近期列表",
    })

    return cases


def generate_cases_cases(pokb: dict) -> list[dict]:
    """测试用例管理 — browse, filter, detail, import, export."""
    pk = "/cases"
    cases = []

    # Case 1: Browse and filter
    new_btn = _sel(pk, "新建用例", pokb)
    search = _sel(pk, "搜索", pokb)
    cases.append({
        "sub_function": "测试用例-浏览筛选",
        "test_item": "验证用例列表加载和筛选功能正常",
        "priority": "P0",
        "preconditions": "数据库中存在测试用例",
        "test_steps": [
            _nav_step(1, "打开测试用例页面", pk, "页面加载完成，显示用例表格"),
            {
                "step": 2, "action": "验证用例表格显示", "data": "", "expected": "表格包含用例编号、所属模块、测试标题、优先级等列",
                "selector_hint": "用例数据表格",
                "primary_selector": "[data-testid='stDataFrame']",
                "fallback_selectors": '["table", ".stDataFrame"]',
                "element_type": "other", "action_type": "assert_visible",
            },
            _step(3, "在搜索框输入关键词", "TC-", "表格过滤显示匹配结果", search, "fill", "搜索框"),
            {
                "step": 4, "action": "清空搜索框", "data": "", "expected": "表格恢复显示全部用例",
                "selector_hint": "搜索框", "primary_selector": "", "fallback_selectors": "",
                "element_type": "input", "action_type": "fill",
            },
        ],
        "expected_result": "用例列表正常加载，筛选功能正常过滤",
        "module_path": f"{PROJECT}/测试用例/浏览筛选",
    })

    # Case 2: Create new case
    cases.append({
        "sub_function": "测试用例-新建用例",
        "test_item": "验证新建用例表单可正常填写和提交",
        "priority": "P0",
        "preconditions": "平台已启动",
        "test_steps": [
            _nav_step(1, "打开测试用例页面", pk, "页面加载完成"),
            _step(2, "点击新建用例按钮", "", "弹出新建用例表单", new_btn, "click", "新建用例按钮"),
            {
                "step": 3, "action": "填写测试项名称", "data": "验证页面加载正常",
                "expected": "输入框显示已填写内容",
                "selector_hint": "测试项输入框", "primary_selector": "", "fallback_selectors": "",
                "element_type": "input", "action_type": "fill",
            },
            {
                "step": 4, "action": "填写模块路径", "data": "测试用例 > 功能验证",
                "expected": "输入框显示已填写内容",
                "selector_hint": "模块路径输入框", "primary_selector": "", "fallback_selectors": "",
                "element_type": "input", "action_type": "fill",
            },
            {
                "step": 5, "action": "点击保存按钮", "data": "", "expected": "提示保存成功，用例列表中出现新用例",
                "selector_hint": "保存按钮", "primary_selector": "button:has-text('保存')",
                "fallback_selectors": '["button[type=\"submit\"]", "button:has-text(\"Save\")"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "新用例成功创建并出现在列表中",
        "module_path": f"{PROJECT}/测试用例/新建用例",
    })

    # Case 3: View case detail
    detail_sel = _sel(pk, "查看详情", pokb)
    cases.append({
        "sub_function": "测试用例-查看详情",
        "test_item": "验证选择用例后可查看结构化详情",
        "priority": "P1",
        "preconditions": "数据库中存在测试用例",
        "test_steps": [
            _nav_step(1, "打开测试用例页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "从下拉框选择一条用例", "data": "",
                "expected": "详情区域展开，显示元数据卡片、前置条件、步骤表格、预期结果",
                "selector_hint": "选择用例下拉框", "primary_selector": detail_sel.get("primary_selector", ""),
                "fallback_selectors": "", "element_type": "select", "action_type": "select",
            },
        ],
        "expected_result": "用例详情正确展示元数据、步骤和预期结果",
        "module_path": f"{PROJECT}/测试用例/查看详情",
    })

    # Case 4: Import Excel
    import_btn = _sel(pk, "导入用例", pokb)
    cases.append({
        "sub_function": "测试用例-导入用例",
        "test_item": "验证Excel导入功能可用",
        "priority": "P1",
        "preconditions": "准备好符合模板格式的Excel文件",
        "test_steps": [
            _nav_step(1, "打开测试用例页面", pk, "页面加载完成"),
            _step(2, "点击导入用例按钮", "", "展开导入选项", import_btn, "click", "导入用例按钮"),
            {
                "step": 3, "action": "选择Excel格式", "data": "Excel (.xlsx)", "expected": "显示文件上传区域",
                "selector_hint": "格式选择", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
        ],
        "expected_result": "导入界面正确展示，可上传文件",
        "module_path": f"{PROJECT}/测试用例/导入用例",
    })

    # Case 5: Export Excel
    export_btn = _sel(pk, "导出用例", pokb)
    cases.append({
        "sub_function": "测试用例-导出用例",
        "test_item": "验证Excel导出功能可下载文件",
        "priority": "P1",
        "preconditions": "数据库中存在测试用例",
        "test_steps": [
            _nav_step(1, "打开测试用例页面", pk, "页面加载完成"),
            _step(2, "点击导出用例按钮", "", "展开导出选项", export_btn, "click", "导出用例按钮"),
            {
                "step": 3, "action": "选择Excel模板格式", "data": "Excel 模板 (10列)", "expected": "显示下载按钮",
                "selector_hint": "导出格式选择", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
        ],
        "expected_result": "可下载Excel格式的用例文件",
        "module_path": f"{PROJECT}/测试用例/导出用例",
    })

    return cases


def generate_execute_cases(pokb: dict) -> list[dict]:
    """测试执行 — single/batch execution."""
    pk = "/execute"
    cases = []

    single_tab = _sel(pk, "单用例执行", pokb)
    batch_tab = _sel(pk, "批量执行", pokb)
    case_select = _sel(pk, "选择用例", pokb)

    cases.append({
        "sub_function": "测试执行-单用例执行",
        "test_item": "验证单用例执行功能正常",
        "priority": "P0",
        "preconditions": "数据库中存在可执行用例，Playwright浏览器已安装",
        "test_steps": [
            _nav_step(1, "打开测试执行页面", pk, "页面加载完成"),
            _step(2, "切换到单用例执行标签", "", "显示单用例执行配置区域", single_tab, "click", "单用例执行标签"),
            {
                "step": 3, "action": "选择目标用例", "data": "", "expected": "下拉框显示可用用例列表",
                "selector_hint": "选择用例下拉框", "primary_selector": case_select.get("primary_selector", ""),
                "fallback_selectors": "", "element_type": "select", "action_type": "select",
            },
            {
                "step": 4, "action": "点击执行按钮", "data": "", "expected": "开始执行，显示步骤日志和进度",
                "selector_hint": "执行按钮", "primary_selector": "button:has-text('执行')",
                "fallback_selectors": '["button[type=\"primary\"]"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "用例执行完成，显示通过/失败结果和耗时",
        "module_path": f"{PROJECT}/测试执行/单用例执行",
    })

    cases.append({
        "sub_function": "测试执行-批量执行",
        "test_item": "验证批量执行配置和启动功能",
        "priority": "P0",
        "preconditions": "数据库中存在多条可执行用例",
        "test_steps": [
            _nav_step(1, "打开测试执行页面", pk, "页面加载完成"),
            _step(2, "切换到批量执行标签", "", "显示批量执行配置区域", batch_tab, "click", "批量执行标签"),
            {
                "step": 3, "action": "选择目标模块", "data": "", "expected": "显示可用模块列表",
                "selector_hint": "模块选择器", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            {
                "step": 4, "action": "点击执行按钮", "data": "", "expected": "开始批量执行，显示实时进度条和状态",
                "selector_hint": "批量执行按钮", "primary_selector": "button:has-text('执行')",
                "fallback_selectors": '["button[type=\"primary\"]"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "批量执行完成，显示通过/失败汇总和明细",
        "module_path": f"{PROJECT}/测试执行/批量执行",
    })

    return cases


def generate_plans_cases(pokb: dict) -> list[dict]:
    """测试计划 — list, create, execute."""
    pk = "/plans"
    cases = []

    list_tab = _sel(pk, "计划列表", pokb)
    create_tab = _sel(pk, "创建计划", pokb)
    exec_btn = _sel(pk, "执行", pokb)

    cases.append({
        "sub_function": "测试计划-查看列表",
        "test_item": "验证计划列表正确展示所有计划",
        "priority": "P0",
        "preconditions": "数据库中存在测试计划",
        "test_steps": [
            _nav_step(1, "打开测试计划页面", pk, "页面加载完成"),
            _step(2, "切换到计划列表标签", "", "显示计划摘要指标和计划卡片", list_tab, "click", "计划列表标签"),
            {
                "step": 3, "action": "验证计划卡片内容", "data": "", "expected": "每张卡片显示计划名称、状态、类型、用例数、通过率",
                "selector_hint": "计划卡片", "primary_selector": "[data-testid='stExpander']",
                "fallback_selectors": '["[data-testid=\"stVerticalBlock\"]"]',
                "element_type": "other", "action_type": "assert_visible",
            },
        ],
        "expected_result": "计划列表正确展示摘要和卡片",
        "module_path": f"{PROJECT}/测试计划/查看列表",
    })

    cases.append({
        "sub_function": "测试计划-创建计划",
        "test_item": "验证创建测试计划功能正常",
        "priority": "P0",
        "preconditions": "数据库中存在测试用例",
        "test_steps": [
            _nav_step(1, "打开测试计划页面", pk, "页面加载完成"),
            _step(2, "切换到创建计划标签", "", "显示创建计划表单", create_tab, "click", "创建计划标签"),
            {
                "step": 3, "action": "填写计划名称", "data": "自动化测试计划",
                "expected": "输入框显示已填写内容",
                "selector_hint": "计划名称输入框", "primary_selector": "", "fallback_selectors": "",
                "element_type": "input", "action_type": "fill",
            },
            {
                "step": 4, "action": "选择计划类型", "data": "冒烟测试", "expected": "显示冒烟测试选项被选中",
                "selector_hint": "计划类型选择", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            {
                "step": 5, "action": "点击保存计划按钮", "data": "", "expected": "提示保存成功，计划列表中出现新计划",
                "selector_hint": "保存计划按钮", "primary_selector": "button:has-text('保存计划')",
                "fallback_selectors": '["button[type=\"submit\"]"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "新计划成功创建并出现在列表中",
        "module_path": f"{PROJECT}/测试计划/创建计划",
    })

    cases.append({
        "sub_function": "测试计划-执行计划",
        "test_item": "验证执行计划按钮功能正常",
        "priority": "P1",
        "preconditions": "存在状态为待执行的测试计划",
        "test_steps": [
            _nav_step(1, "打开测试计划页面", pk, "页面加载完成"),
            _step(2, "切换到计划列表标签", "", "显示计划卡片列表", list_tab, "click", "计划列表标签"),
            _step(3, "点击计划的执行按钮", "", "开始执行计划，显示进度条", exec_btn, "click", "执行按钮"),
        ],
        "expected_result": "计划开始执行，进度和结果正确展示",
        "module_path": f"{PROJECT}/测试计划/执行计划",
    })

    return cases


def generate_executions_cases(pokb: dict) -> list[dict]:
    """执行历史 — query, detail."""
    pk = "/executions"
    cases = []

    search_input = _sel(pk, "搜索用例ID", pokb)
    detail_select = _sel(pk, "查看执行详情", pokb)

    cases.append({
        "sub_function": "执行历史-查询历史",
        "test_item": "验证执行历史列表正确加载和筛选",
        "priority": "P1",
        "preconditions": "数据库中存在执行记录",
        "test_steps": [
            _nav_step(1, "打开执行历史页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "验证统计行显示", "data": "", "expected": "显示总执行数、通过率、平均耗时",
                "selector_hint": "统计指标行", "primary_selector": "[data-testid='stMetric']",
                "fallback_selectors": '["[data-testid=\"stMetricLabel\"]"]',
                "element_type": "text", "action_type": "assert_visible",
            },
            _step(3, "输入用例ID搜索", "TC-", "表格过滤显示匹配结果",
                  {"primary_selector": search_input.get("primary_selector", ""),
                   "fallback_selectors": search_input.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "搜索输入框"),
        ],
        "expected_result": "执行历史正确加载，筛选功能正常",
        "module_path": f"{PROJECT}/执行历史/查询历史",
    })

    cases.append({
        "sub_function": "执行历史-查看详情",
        "test_item": "验证可选择执行记录查看详细信息",
        "priority": "P2",
        "preconditions": "数据库中存在执行记录",
        "test_steps": [
            _nav_step(1, "打开执行历史页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "从下拉框选择执行记录", "data": "",
                "expected": "展开详情：exec_id、case_id、结果、失败原因、耗时",
                "selector_hint": "选择执行记录下拉框",
                "primary_selector": detail_select.get("primary_selector", ""),
                "fallback_selectors": "", "element_type": "select", "action_type": "select",
            },
        ],
        "expected_result": "执行详情完整展示",
        "module_path": f"{PROJECT}/执行历史/查看详情",
    })

    return cases


def generate_defects_cases(pokb: dict) -> list[dict]:
    """缺陷追踪 — list, detail, batch, AI diagnosis, TAPD sync."""
    pk = "/defects"
    cases = []

    search = _sel(pk, "搜索", pokb)
    batch_sel = _sel(pk, "批量选择缺陷", pokb)
    detail_sel = _sel(pk, "查看缺陷详情", pokb)
    sync_btn = _sel(pk, "同步到 TAPD", pokb)

    cases.append({
        "sub_function": "缺陷追踪-浏览缺陷",
        "test_item": "验证缺陷列表正确展示和筛选",
        "priority": "P0",
        "preconditions": "数据库中存在缺陷记录",
        "test_steps": [
            _nav_step(1, "打开缺陷追踪页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "验证统计行显示", "data": "", "expected": "显示未关闭、已修复、待验收、已关闭、严重数量",
                "selector_hint": "缺陷统计行", "primary_selector": "[data-testid='stMetric']",
                "fallback_selectors": '["[data-testid=\"stMetricLabel\"]"]',
                "element_type": "text", "action_type": "assert_visible",
            },
            _step(3, "在搜索框输入关键词", "缺陷", "列表过滤显示匹配结果",
                  {"primary_selector": search.get("primary_selector", ""),
                   "fallback_selectors": search.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "搜索框"),
        ],
        "expected_result": "缺陷列表正确加载和筛选",
        "module_path": f"{PROJECT}/缺陷追踪/浏览缺陷",
    })

    cases.append({
        "sub_function": "缺陷追踪-查看详情",
        "test_item": "验证选择缺陷后展示完整详情和操作按钮",
        "priority": "P1",
        "preconditions": "数据库中存在缺陷记录",
        "test_steps": [
            _nav_step(1, "打开缺陷追踪页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "选择一条缺陷查看详情", "data": "",
                "expected": "展开详情区，显示基本信息、状态流转按钮、AI诊断按钮",
                "selector_hint": "缺陷详情选择器",
                "primary_selector": detail_sel.get("primary_selector", ""),
                "fallback_selectors": "", "element_type": "select", "action_type": "select",
            },
        ],
        "expected_result": "缺陷详情正确展示，操作按钮可见",
        "module_path": f"{PROJECT}/缺陷追踪/查看详情",
    })

    cases.append({
        "sub_function": "缺陷追踪-批量更新",
        "test_item": "验证批量修改缺陷状态功能",
        "priority": "P1",
        "preconditions": "存在多条缺陷",
        "test_steps": [
            _nav_step(1, "打开缺陷追踪页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "多选缺陷", "data": "", "expected": "勾选的缺陷高亮显示",
                "selector_hint": "批量选择缺陷",
                "primary_selector": batch_sel.get("primary_selector", ""),
                "fallback_selectors": "", "element_type": "select", "action_type": "select",
            },
            {
                "step": 3, "action": "选择目标状态并执行批量更新", "data": "已关闭",
                "expected": "提示批量更新成功，缺陷状态变更",
                "selector_hint": "批量更新按钮", "primary_selector": "button:has-text('执行批量更新')",
                "fallback_selectors": '["button:has-text(\"批量\")"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "缺陷状态批量更新成功",
        "module_path": f"{PROJECT}/缺陷追踪/批量操作",
    })

    return cases


def generate_knowledge_cases(pokb: dict) -> list[dict]:
    """知识库 — search, upload, document list, POKB browser."""
    pk = "/knowledge"
    cases = []

    search_btn = _sel(pk, "搜索", pokb)
    upload_btn = _sel(pk, "上传文档", pokb)
    doc_list_btn = _sel(pk, "文档列表", pokb)
    pokb_btn = _sel(pk, "POKB 浏览器", pokb)
    search_input = _sel(pk, "搜索查询", pokb)

    cases.append({
        "sub_function": "知识库-搜索知识",
        "test_item": "验证知识库搜索功能正常",
        "priority": "P0",
        "preconditions": "知识库中已导入至少一个文档",
        "test_steps": [
            _nav_step(1, "打开知识库页面", pk, "页面加载完成，显示统计概览"),
            _step(2, "切换到搜索标签", "", "显示搜索输入框", search_btn, "click", "搜索标签"),
            _step(3, "输入搜索关键词并搜索", "测试用例", "返回top-5相关结果，含标题、内容和相关性评分",
                  {"primary_selector": search_input.get("primary_selector", ""),
                   "fallback_selectors": search_input.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "搜索输入框"),
        ],
        "expected_result": "搜索返回相关文档片段",
        "module_path": f"{PROJECT}/知识库/搜索知识",
    })

    cases.append({
        "sub_function": "知识库-上传文档",
        "test_item": "验证文档上传功能可用",
        "priority": "P1",
        "preconditions": "准备好测试用的md或txt文件",
        "test_steps": [
            _nav_step(1, "打开知识库页面", pk, "页面加载完成"),
            _step(2, "切换到上传文档标签", "", "显示上传区域和模块名称输入框", upload_btn, "click", "上传文档标签"),
        ],
        "expected_result": "上传界面正确展示",
        "module_path": f"{PROJECT}/知识库/上传文档",
    })

    cases.append({
        "sub_function": "知识库-文档管理",
        "test_item": "验证文档列表正确展示已导入文档",
        "priority": "P1",
        "preconditions": "已通过上传导入了文档",
        "test_steps": [
            _nav_step(1, "打开知识库页面", pk, "页面加载完成"),
            _step(2, "切换到文档列表标签", "", "显示所有已导入文档表格：标题、类型、片段数、导入时间",
                  doc_list_btn, "click", "文档列表标签"),
        ],
        "expected_result": "文档列表正确展示并可删除",
        "module_path": f"{PROJECT}/知识库/文档管理",
    })

    cases.append({
        "sub_function": "知识库-POKB浏览器",
        "test_item": "验证POKB浏览器展示页面元素注册信息",
        "priority": "P2",
        "preconditions": "POKB中已注册页面元素",
        "test_steps": [
            _nav_step(1, "打开知识库页面", pk, "页面加载完成"),
            _step(2, "切换到POKB浏览器标签", "", "显示最近录入的POKB条目",
                  pokb_btn, "click", "POKB浏览器标签"),
        ],
        "expected_result": "POKB条目正确展示element_name、selector和page_name",
        "module_path": f"{PROJECT}/知识库/POKB浏览器",
    })

    return cases


def generate_generation_cases(pokb: dict) -> list[dict]:
    """AI 用例生成 — generate, review."""
    pk = "/generation"
    cases = []

    gen_tab = _sel(pk, "生成用例", pokb)
    review_tab = _sel(pk, "评审用例", pokb)
    module_input = _sel(pk, "模块名称", pokb)
    start_btn = _sel(pk, "开始生成", pokb)

    cases.append({
        "sub_function": "AI生成-生成用例",
        "test_item": "验证AI用例生成功能界面正常加载",
        "priority": "P0",
        "preconditions": "平台已启动，LLM API Key已配置（或使用Stub模式）",
        "test_steps": [
            _nav_step(1, "打开AI生成页面", pk, "页面加载完成"),
            _step(2, "切换到生成用例标签", "", "显示模块名称输入框和最大生成数设置", gen_tab, "click", "生成用例标签"),
            _step(3, "输入模块名称", "登录模块", "输入框显示已输入内容",
                  {"primary_selector": module_input.get("primary_selector", ""),
                   "fallback_selectors": module_input.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "模块名称输入框"),
            _step(4, "点击开始生成按钮", "", "生成过程显示，完成后展示生成的用例",
                  start_btn, "click", "开始生成按钮"),
        ],
        "expected_result": "用例生成完成，展示结构化用例详情",
        "module_path": f"{PROJECT}/AI 用例生成/生成用例",
    })

    cases.append({
        "sub_function": "AI生成-评审用例",
        "test_item": "验证评审用例功能可正常操作",
        "priority": "P1",
        "preconditions": "存在待评审状态的用例",
        "test_steps": [
            _nav_step(1, "打开AI生成页面", pk, "页面加载完成"),
            _step(2, "切换到评审用例标签", "", "显示待评审用例列表（最多20条）", review_tab, "click", "评审用例标签"),
            {
                "step": 3, "action": "点击评审通过按钮", "data": "", "expected": "该用例评审状态变为通过",
                "selector_hint": "评审通过按钮", "primary_selector": "button:has-text('评审通过')",
                "fallback_selectors": '["button:has-text(\"通过\")"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "评审操作成功，用例状态变更",
        "module_path": f"{PROJECT}/AI 用例生成/评审用例",
    })

    return cases


def generate_analytics_cases(pokb: dict) -> list[dict]:
    """趋势分析 — KPI, charts, module distribution."""
    pk = "/analytics"
    cases = []

    cases.append({
        "sub_function": "趋势分析-KPI总览",
        "test_item": "验证趋势分析页面KPI指标和图表正常加载",
        "priority": "P1",
        "preconditions": "数据库中有执行记录和缺陷数据",
        "test_steps": [
            _nav_step(1, "打开趋势分析页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "验证KPI指标卡片", "data": "", "expected": "显示总执行数、平均通过率、新增缺陷、统计天数",
                "selector_hint": "KPI指标卡片", "primary_selector": "[data-testid='stMetric']",
                "fallback_selectors": '["[data-testid=\"stMetricLabel\"]"]',
                "element_type": "text", "action_type": "assert_visible",
            },
            {
                "step": 3, "action": "验证图表显示", "data": "", "expected": "显示通过率趋势图和缺陷发现数柱状图",
                "selector_hint": "趋势图表", "primary_selector": "[data-testid='stVegaLiteChart']",
                "fallback_selectors": '["canvas", ".stChart"]',
                "element_type": "other", "action_type": "assert_visible",
            },
        ],
        "expected_result": "趋势分析页面所有组件正确渲染",
        "module_path": f"{PROJECT}/趋势分析/KPI总览",
    })

    cases.append({
        "sub_function": "趋势分析-模块故障分布",
        "test_item": "验证模块故障分布表格正确展示",
        "priority": "P2",
        "preconditions": "有执行失败记录",
        "test_steps": [
            _nav_step(1, "打开趋势分析页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "滚动到模块故障分布区域", "data": "", "expected": "显示模块名称、失败数、总计、失败率",
                "selector_hint": "", "primary_selector": "", "fallback_selectors": "",
                "element_type": "", "action_type": "scroll",
            },
        ],
        "expected_result": "模块故障分布数据正确",
        "module_path": f"{PROJECT}/趋势分析/模块故障",
    })

    return cases


def generate_schedule_cases(pokb: dict) -> list[dict]:
    """定时执行 — scheduler lifecycle, cron management."""
    pk = "/schedule"
    cases = []

    start_btn = _sel(pk, "启动", pokb)
    interval_input = _sel(pk, "轮询间隔", pokb)
    concurrency_input = _sel(pk, "并发数", pokb)
    cron_input = _sel(pk, "Cron", pokb)
    save_cron_btn = _sel(pk, "保存定时", pokb)

    cases.append({
        "sub_function": "定时执行-启动调度器",
        "test_item": "验证调度器启动和状态变更",
        "priority": "P0",
        "preconditions": "调度器处于停止状态",
        "test_steps": [
            _nav_step(1, "打开定时执行页面", pk, "页面加载完成，显示调度器状态"),
            _step(2, "配置轮询间隔", "60", "输入框显示60",
                  {"primary_selector": interval_input.get("primary_selector", ""),
                   "fallback_selectors": interval_input.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "轮询间隔输入框"),
            _step(3, "点击启动按钮", "", "调度器状态变为运行中，显示绿色指示灯",
                  start_btn, "click", "启动按钮"),
        ],
        "expected_result": "调度器成功启动，状态显示运行中",
        "module_path": f"{PROJECT}/定时执行/启动调度器",
    })

    cases.append({
        "sub_function": "定时执行-设置定时",
        "test_item": "验证为计划设置Cron定时功能",
        "priority": "P1",
        "preconditions": "存在未设置定时的计划",
        "test_steps": [
            _nav_step(1, "打开定时执行页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "选择目标计划", "data": "", "expected": "下拉框显示可选计划",
                "selector_hint": "选择计划下拉框", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            _step(3, "输入Cron表达式", "0 9 * * 1-5", "输入框显示表达式，验证通过",
                  {"primary_selector": cron_input.get("primary_selector", ""),
                   "fallback_selectors": cron_input.get("fallback_selectors", []),
                   "element_type": "input"}, "fill", "Cron输入框"),
            _step(4, "点击保存定时按钮", "", "提示保存成功，计划显示Cron表达式",
                  save_cron_btn, "click", "保存定时按钮"),
        ],
        "expected_result": "定时设置成功，计划显示Cron表达式",
        "module_path": f"{PROJECT}/定时执行/设置定时",
    })

    cases.append({
        "sub_function": "定时执行-快捷预设",
        "test_item": "验证Cron快捷预设按钮功能",
        "priority": "P2",
        "preconditions": "在添加定时计划区域",
        "test_steps": [
            _nav_step(1, "打开定时执行页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "点击工作日9:00预设按钮", "data": "", "expected": "Cron输入框自动填充 0 9 * * 1-5",
                "selector_hint": "工作日9:00按钮", "primary_selector": "button:has-text('工作日 9:00')",
                "fallback_selectors": '["button:has-text(\"工作日\")"]',
                "element_type": "button", "action_type": "click",
            },
        ],
        "expected_result": "Cron输入框自动填充对应表达式",
        "module_path": f"{PROJECT}/定时执行/快捷预设",
    })

    return cases


def generate_reports_cases(pokb: dict) -> list[dict]:
    """报告中心 — plan report, defect report."""
    pk = "/reports"
    cases = []

    gen_report_btn = _sel(pk, "生成报告", pokb)

    cases.append({
        "sub_function": "报告中心-计划报告",
        "test_item": "验证计划执行报告生成功能",
        "priority": "P1",
        "preconditions": "存在已执行的测试计划",
        "test_steps": [
            _nav_step(1, "打开报告中心页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "选择报告类型为计划执行报告", "data": "计划执行报告", "expected": "显示计划选择器",
                "selector_hint": "报告类型选择", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            {
                "step": 3, "action": "选择目标计划", "data": "", "expected": "计划被选中",
                "selector_hint": "计划选择器", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            _step(4, "点击生成报告按钮", "", "报告生成成功，显示HTML预览和下载按钮",
                  gen_report_btn, "click", "生成报告按钮"),
        ],
        "expected_result": "报告生成成功，可预览和下载",
        "module_path": f"{PROJECT}/报告中心/计划报告",
    })

    cases.append({
        "sub_function": "报告中心-缺陷报告",
        "test_item": "验证缺陷汇总报告生成功能",
        "priority": "P2",
        "preconditions": "数据库中存在缺陷记录",
        "test_steps": [
            _nav_step(1, "打开报告中心页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "选择报告类型为缺陷汇总报告", "data": "缺陷汇总报告", "expected": "显示统计天数选择器",
                "selector_hint": "报告类型选择", "primary_selector": "", "fallback_selectors": "",
                "element_type": "select", "action_type": "select",
            },
            _step(3, "点击生成缺陷报告按钮", "", "报告生成成功，显示HTML预览",
                  gen_report_btn, "click", "生成缺陷报告按钮"),
        ],
        "expected_result": "缺陷汇总报告正确展示",
        "module_path": f"{PROJECT}/报告中心/缺陷报告",
    })

    return cases


def generate_settings_cases(pokb: dict) -> list[dict]:
    """系统设置 — AI, execution, notification, database config."""
    pk = "/settings"
    cases = []

    test_conn_btn = _sel(pk, "测试连接", pokb)
    save_ai_btn = _sel(pk, "保存 AI 配置", pokb)
    save_exec_btn = _sel(pk, "保存执行配置", pokb)
    save_notify_btn = _sel(pk, "保存通知配置", pokb)
    backup_btn = _sel(pk, "备份数据库", pokb)
    reset_btn = _sel(pk, "重置数据库", pokb)

    cases.append({
        "sub_function": "系统设置-AI配置",
        "test_item": "验证AI配置表单正常加载和保存",
        "priority": "P0",
        "preconditions": "平台已启动",
        "test_steps": [
            _nav_step(1, "打开系统设置页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开AI配置区域", "data": "", "expected": "显示LLM提供商、模型名称、API Key、Base URL输入框",
                "selector_hint": "AI配置展开区", "primary_selector": "button:has-text('AI 配置')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击测试连接按钮", "", "返回连接测试结果",
                  test_conn_btn, "click", "测试连接按钮"),
            _step(4, "点击保存AI配置按钮", "", "提示保存成功",
                  save_ai_btn, "click", "保存AI配置按钮"),
        ],
        "expected_result": "AI配置保存成功",
        "module_path": f"{PROJECT}/系统设置/AI配置",
    })

    cases.append({
        "sub_function": "系统设置-执行配置",
        "test_item": "验证执行配置可正常修改和保存",
        "priority": "P1",
        "preconditions": "平台已启动",
        "test_steps": [
            _nav_step(1, "打开系统设置页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开执行配置区域", "data": "", "expected": "显示浏览器、超时、视口等配置项",
                "selector_hint": "执行配置展开区", "primary_selector": "button:has-text('执行配置')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击保存执行配置按钮", "", "提示保存成功",
                  save_exec_btn, "click", "保存执行配置按钮"),
        ],
        "expected_result": "执行配置保存成功",
        "module_path": f"{PROJECT}/系统设置/执行配置",
    })

    cases.append({
        "sub_function": "系统设置-数据库管理",
        "test_item": "验证数据库备份功能正常",
        "priority": "P1",
        "preconditions": "数据库文件存在",
        "test_steps": [
            _nav_step(1, "打开系统设置页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开数据库管理区域", "data": "", "expected": "显示数据库大小和操作按钮",
                "selector_hint": "数据库管理展开区", "primary_selector": "button:has-text('数据库管理')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击备份数据库按钮", "", "提示备份成功，备份列表中出现新文件",
                  backup_btn, "click", "备份数据库按钮"),
        ],
        "expected_result": "数据库备份成功",
        "module_path": f"{PROJECT}/系统设置/数据库管理",
    })

    cases.append({
        "sub_function": "系统设置-通知配置",
        "test_item": "验证飞书通知配置可正常保存",
        "priority": "P2",
        "preconditions": "平台已启动",
        "test_steps": [
            _nav_step(1, "打开系统设置页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开通知配置区域", "data": "", "expected": "显示飞书Webhook URL输入框和通知开关",
                "selector_hint": "通知配置展开区", "primary_selector": "button:has-text('通知配置')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击保存通知配置按钮", "", "提示保存成功",
                  save_notify_btn, "click", "保存通知配置按钮"),
        ],
        "expected_result": "通知配置保存成功",
        "module_path": f"{PROJECT}/系统设置/通知配置",
    })

    return cases


def generate_integrations_cases(pokb: dict) -> list[dict]:
    """外部集成 — TAPD, Feishu, MCP."""
    pk = "/integrations"
    cases = []

    pull_btn = _sel(pk, "拉取缺陷", pokb)
    push_btn = _sel(pk, "批量推送", pokb)
    view_remote_btn = _sel(pk, "查看远程", pokb)
    feishu_test_btn = _sel(pk, "发送测试消息", pokb)
    sync_btn = _sel(pk, "同步", pokb)
    project_list_btn = _sel(pk, "项目列表", pokb)

    cases.append({
        "sub_function": "外部集成-TAPD集成",
        "test_item": "验证TAPD集成界面正常加载",
        "priority": "P0",
        "preconditions": "TAPD API凭证已配置",
        "test_steps": [
            _nav_step(1, "打开外部集成页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "验证TAPD操作按钮可见", "data": "", "expected": "显示拉取缺陷、批量推送、查看远程按钮",
                "selector_hint": "TAPD区域", "primary_selector": "button:has-text('TAPD')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "assert_visible",
            },
            _step(3, "点击拉取缺陷按钮", "", "显示从TAPD获取的最新缺陷列表",
                  pull_btn, "click", "拉取缺陷按钮"),
        ],
        "expected_result": "TAPD集成功能正常",
        "module_path": f"{PROJECT}/外部集成/TAPD集成",
    })

    cases.append({
        "sub_function": "外部集成-飞书通知",
        "test_item": "验证飞书通知测试消息功能",
        "priority": "P1",
        "preconditions": "飞书Webhook URL已配置",
        "test_steps": [
            _nav_step(1, "打开外部集成页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开飞书通知区域", "data": "", "expected": "显示飞书Webhook URL和发送测试消息按钮",
                "selector_hint": "飞书通知展开区", "primary_selector": "button:has-text('飞书')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击发送测试消息按钮", "", "飞书群收到测试通知",
                  feishu_test_btn, "click", "发送测试消息按钮"),
        ],
        "expected_result": "飞书测试消息发送成功",
        "module_path": f"{PROJECT}/外部集成/飞书通知",
    })

    cases.append({
        "sub_function": "外部集成-MCP连接器",
        "test_item": "验证MCP设计平台连接器功能",
        "priority": "P2",
        "preconditions": "MCP连接器已注册",
        "test_steps": [
            _nav_step(1, "打开外部集成页面", pk, "页面加载完成"),
            {
                "step": 2, "action": "展开MCP连接器区域", "data": "", "expected": "显示同步和项目列表按钮",
                "selector_hint": "MCP连接器展开区", "primary_selector": "button:has-text('MCP')",
                "fallback_selectors": '["[data-testid=\"stExpander\"]"]',
                "element_type": "button", "action_type": "click",
            },
            _step(3, "点击项目列表按钮", "", "显示可访问的设计项目",
                  project_list_btn, "click", "项目列表按钮"),
        ],
        "expected_result": "MCP连接器功能正常",
        "module_path": f"{PROJECT}/外部集成/MCP连接器",
    })

    return cases


# ── Save to CaseStore ───────────────────────────────────────

def save_cases(store: CaseStore, cases: list[dict]) -> int:
    """Save case dicts to the store, returning count saved."""
    saved = 0
    for c in cases:
        steps_data = c.get("test_steps", [])
        steps = []
        for s in steps_data:
            import json as _json
            fb_raw = s.get("fallback_selectors", "")
            if isinstance(fb_raw, list):
                fb_str = _json.dumps(fb_raw, ensure_ascii=False)
            else:
                fb_str = fb_raw or ""
            steps.append(TestStep(
                step=s.get("step", len(steps) + 1),
                action=s.get("action", ""),
                data=s.get("data", ""),
                expected=s.get("expected", ""),
                selector_hint=s.get("selector_hint", ""),
                primary_selector=s.get("primary_selector", ""),
                fallback_selectors=fb_str,
                element_type=s.get("element_type", ""),
                action_type=s.get("action_type", ""),
            ))

        case = TestCase(
            sub_function=c.get("sub_function", ""),
            test_item=c.get("test_item", ""),
            priority=c.get("priority", "P2"),
            preconditions=c.get("preconditions", ""),
            test_steps=steps,
            expected_result=c.get("expected_result", ""),
            module_path=c.get("module_path", ""),
            case_type="功能测试",
            source_type="AI生成",
            review_status="待评审",
        )
        try:
            case_id = store.insert(case)
            saved += 1
            print(f"  [+] {case_id}: {c['test_item'][:50]}...")
        except Exception as e:
            print(f"  [!] 保存失败: {e}")
    return saved


# ── Main ────────────────────────────────────────────────────

def main():
    import sys
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    store = CaseStore("data/platform.db")
    pokb = PageObjectKB("data/platform.db")

    # Load POKB entries grouped by page
    all_entries = pokb.list_all()
    pokb_by_page: dict[str, list[dict]] = {}
    for e in all_entries:
        key = e.get("page_url", "/")
        pokb_by_page.setdefault(key, []).append(e)
    print(f"Loaded {len(all_entries)} POKB entries across {len(pokb_by_page)} pages\n")

    # Generate cases per module
    modules = [
        ("仪表板", generate_dashboard_cases),
        ("测试用例", generate_cases_cases),
        ("测试执行", generate_execute_cases),
        ("测试计划", generate_plans_cases),
        ("执行历史", generate_executions_cases),
        ("缺陷追踪", generate_defects_cases),
        ("知识库", generate_knowledge_cases),
        ("AI 用例生成", generate_generation_cases),
        ("趋势分析", generate_analytics_cases),
        ("定时执行", generate_schedule_cases),
        ("报告中心", generate_reports_cases),
        ("系统设置", generate_settings_cases),
        ("外部集成", generate_integrations_cases),
    ]

    total_saved = 0
    for name, gen_func in modules:
        print(f"\n{'='*50}")
        print(f"[ ] 生成 {name} 模块用例...")
        cases = gen_func(pokb_by_page)
        saved = save_cases(store, cases)
        total_saved += saved
        print(f"  [✓] {name}: {saved} 条用例")

    print(f"\n{'='*50}")
    print(f"总计生成: {total_saved} 条用例")
    print(f"数据库: {store.db_path}")

    # Summary by module
    rows = store._conn.execute(
        "SELECT module_path, COUNT(*) as cnt FROM test_cases GROUP BY module_path ORDER BY cnt DESC"
    ).fetchall()
    print("\n模块分布:")
    for r in rows:
        print(f"  {r['module_path']}: {r['cnt']}")

    store.close()
    pokb.close()


if __name__ == "__main__":
    main()
