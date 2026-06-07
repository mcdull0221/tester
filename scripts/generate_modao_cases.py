"""Generate comprehensive test cases for Modao prototype "示例平台V20250526".

Uses improved methodology:
- Equivalence class, boundary value, decision table, state transition coverage
- Positive (40%) + Negative (30%) + Boundary (20%) + State (10%) scenario types
- Specific test data with variations
- Full execution metadata (selectors, action types, element types)
"""
import sys
sys.path.insert(0, ".")

from src.storage.case_model import TestCase, TestStep
from src.storage.case_store import CaseStore

store = CaseStore("data/platform.db")
cases = []

# ============================================================
# Module 1: 点位管理 — Page load, search, list, navigation
# ============================================================

mod = "点位管理"

# -- Positive: Page load --
cases.append(TestCase(
    sub_function=f"{mod}-页面加载", test_item="验证点位管理页面正常加载并显示完整列表",
    priority="P0", preconditions="已登录系统，数据库中存在至少5条网点数据",
    test_steps=[
        TestStep(step=1, action="打开点位管理页面", action_type="navigate", data="/点位管理",
                 expected="页面标题显示'点位管理'，列表表格加载完成", selector_hint="页面标题",
                 primary_selector="h1", fallback_selectors="[data-testid='page-title']", element_type="text"),
        TestStep(step=2, action="验证表格列头", action_type="assert_visible", data="",
                 expected="表格列包含: 序号、网点名称、所属代理、区域、设备数量、状态、操作",
                 selector_hint="表格列头", primary_selector="thead th", fallback_selectors="[role='columnheader']", element_type="table"),
        TestStep(step=3, action="验证数据行加载", action_type="assert_visible", data="",
                 expected="表格至少显示1行数据，每行包含操作按钮", selector_hint="表格数据行",
                 primary_selector="tbody tr", fallback_selectors="[role='row']:not(:first-child)", element_type="table"),
        TestStep(step=4, action="验证分页信息", action_type="assert_text", data="",
                 expected="分页区域显示页码和总记录数", selector_hint="分页组件",
                 primary_selector=".pagination", fallback_selectors="[role='navigation']", element_type="text"),
    ],
    expected_result="页面完整加载，表格数据准确显示，分页功能可见",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 页面加载+列表渲染+分页验证",
))

# -- Positive: Search by name --
cases.append(TestCase(
    sub_function=f"{mod}-搜索功能", test_item="按网点名称关键字搜索并返回匹配结果",
    priority="P1", preconditions="已登录系统，点位管理页面已加载，存在名称含'浦东'的网点",
    test_steps=[
        TestStep(step=1, action="在搜索框输入网点名称关键字", action_type="fill", data="浦东",
                 expected="搜索框显示输入内容", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']", "input[name='keyword']"], element_type="input"),
        TestStep(step=2, action="点击搜索按钮", action_type="click", data="",
                 expected="列表刷新，仅显示名称含'浦东'的网点", selector_hint="搜索按钮",
                 primary_selector="button:has-text('搜索')", fallback_selectors=["button[aria-label='搜索']", ".search-btn"], element_type="button"),
        TestStep(step=3, action="验证搜索结果", action_type="assert_text", data="",
                 expected="表格中显示的网点名称均包含'浦东'", selector_hint="搜索结果行",
                 primary_selector="tbody tr td:nth-child(2)", fallback_selectors=["td.column-name"], element_type="text"),
    ],
    expected_result="搜索功能正常，列表按关键字正确筛选",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="等价类: 有效搜索关键字",
))

# -- Positive: Search with no results --
cases.append(TestCase(
    sub_function=f"{mod}-搜索功能", test_item="搜索不存在的网点名称时显示空结果",
    priority="P2", preconditions="已登录系统，点位管理页面已加载",
    test_steps=[
        TestStep(step=1, action="搜索不存在的网点名称", action_type="fill", data="不存在的网点XYZ123",
                 expected="搜索框显示输入内容", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']"], element_type="input"),
        TestStep(step=2, action="点击搜索按钮", action_type="click", data="",
                 expected="列表显示'暂无数据'或空状态提示", selector_hint="空状态提示",
                 primary_selector=".empty-state", fallback_selectors=["td[colspan]", ".no-data"], element_type="text"),
    ],
    expected_result="无匹配结果时显示空状态提示，而非空白或报错",
    module_path=f"示例平台/{mod}", scenario_type="boundary",
    remark="边界条件: 空结果集。等价类: 无效搜索关键字",
))

# -- Positive: Clear search --
cases.append(TestCase(
    sub_function=f"{mod}-搜索功能", test_item="清空搜索条件后恢复完整列表",
    priority="P2", preconditions="已登录系统，点位管理页面已加载，当前有搜索结果",
    test_steps=[
        TestStep(step=1, action="执行一次搜索", action_type="fill", data="浦东",
                 expected="列表筛选显示搜索结果", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']"], element_type="input"),
        TestStep(step=2, action="点击搜索按钮", action_type="click", data="",
                 expected="列表显示筛选结果", selector_hint="搜索按钮",
                 primary_selector="button:has-text('搜索')", fallback_selectors=[".search-btn"], element_type="button"),
        TestStep(step=3, action="清空搜索框", action_type="fill", data="",
                 expected="搜索框内容清空", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']"], element_type="input"),
        TestStep(step=4, action="再次点击搜索", action_type="click", data="",
                 expected="列表恢复显示全部网点", selector_hint="搜索按钮",
                 primary_selector="button:has-text('搜索')", fallback_selectors=[".search-btn"], element_type="button"),
    ],
    expected_result="清空搜索后恢复完整列表，可重新浏览所有网点",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 重置搜索条件",
))

# -- Negative: Special characters in search --
cases.append(TestCase(
    sub_function=f"{mod}-搜索功能", test_item="输入特殊字符搜索时系统不崩溃",
    priority="P2", preconditions="已登录系统，点位管理页面已加载",
    test_steps=[
        TestStep(step=1, action="输入SQL注入字符", action_type="fill", data="' OR '1'='1",
                 expected="搜索框接受输入", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']"], element_type="input"),
        TestStep(step=2, action="点击搜索", action_type="click", data="",
                 expected="系统不报错、不崩溃，正常返回结果或空结果", selector_hint="搜索按钮",
                 primary_selector="button:has-text('搜索')", fallback_selectors=[".search-btn"], element_type="button"),
        TestStep(step=3, action="输入XSS脚本标签", action_type="fill", data="<script>alert(1)</script>",
                 expected="搜索框接受输入", selector_hint="搜索输入框",
                 primary_selector="input[placeholder*='搜索']", fallback_selectors=["input[type='search']"], element_type="input"),
        TestStep(step=4, action="点击搜索", action_type="click", data="",
                 expected="页面不弹窗、不执行脚本、不报错", selector_hint="搜索按钮",
                 primary_selector="button:has-text('搜索')", fallback_selectors=[".search-btn"], element_type="button"),
    ],
    expected_result="系统对特殊字符做安全处理，不发生注入或XSS攻击",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="安全测试: SQL注入+XSS防御。等价类: 非法输入",
))

# -- Positive: Navigate to add page --
cases.append(TestCase(
    sub_function=f"{mod}-页面导航", test_item="点击'新增网点'按钮正确跳转到新增页面",
    priority="P1", preconditions="已登录系统，点位管理页面已加载",
    test_steps=[
        TestStep(step=1, action="点击新增网点按钮", action_type="click", data="",
                 expected="页面跳转，URL变化", selector_hint="新增网点按钮",
                 primary_selector="button:has-text('新增')", fallback_selectors=["a:has-text('新增网点')", "[data-testid='add-site-btn']"], element_type="button"),
        TestStep(step=2, action="验证新增页面加载", action_type="assert_visible", data="",
                 expected="页面显示新增表单，包含网点名称、所属代理等字段", selector_hint="新增表单",
                 primary_selector="form", fallback_selectors=[".form-container", "[role='form']"], element_type="form"),
    ],
    expected_result="正确跳转到新增网点页面，表单完整显示",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 导航跳转",
))

# -- Positive: Row action buttons --
cases.append(TestCase(
    sub_function=f"{mod}-行操作", test_item="验证列表每行的操作按钮正常显示",
    priority="P2", preconditions="已登录系统，点位管理页面已加载，列表不为空",
    test_steps=[
        TestStep(step=1, action="查看第一行操作列", action_type="assert_visible", data="",
                 expected="操作列包含编辑和查看按钮", selector_hint="操作按钮",
                 primary_selector="tbody tr:first-child td:last-child button", fallback_selectors=["tbody tr:first-child .action-btn"], element_type="button"),
        TestStep(step=2, action="鼠标悬停在第一行", action_type="hover", data="",
                 expected="行高亮或显示额外操作提示", selector_hint="数据行",
                 primary_selector="tbody tr:first-child", fallback_selectors=["[role='row']:nth-child(2)"], element_type="other"),
    ],
    expected_result="每行操作按钮可正常显示和交互",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 行操作可用性",
))

# -- Boundary: Empty list --
cases.append(TestCase(
    sub_function=f"{mod}-边界场景", test_item="验证无网点数据时列表显示空状态",
    priority="P3", preconditions="已登录系统，数据库无任何网点数据",
    test_steps=[
        TestStep(step=1, action="打开点位管理页面", action_type="navigate", data="/点位管理",
                 expected="页面标题显示'点位管理'", selector_hint="页面标题",
                 primary_selector="h1", fallback_selectors="[data-testid='page-title']", element_type="text"),
        TestStep(step=2, action="验证空状态提示", action_type="assert_text", data="",
                 expected="列表区域显示'暂无数据'或类似空状态提示", selector_hint="空状态区域",
                 primary_selector=".empty-state", fallback_selectors=["td[colspan]", ".ant-empty"], element_type="text"),
    ],
    expected_result="空数据时显示友好的空状态提示，引导用户新增",
    module_path=f"示例平台/{mod}", scenario_type="boundary",
    remark="边界条件: 空列表状态",
))

# ============================================================
# Module 2: 新增网点 — Form validation, submission, cancel
# ============================================================

mod = "新增网点"

# -- Positive: Complete flow --
cases.append(TestCase(
    sub_function=f"{mod}-完整流程", test_item="完整填写所有字段后提交成功，列表显示新增网点",
    priority="P0", preconditions="1. 已登录系统\n2. 已进入新增网点页面\n3. 代理列表不为空",
    test_steps=[
        TestStep(step=1, action="选择所属代理", action_type="select", data="上海代理公司",
                 expected="下拉框显示'上海代理公司'", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']", "div[data-baseweb='select']"], element_type="select"),
        TestStep(step=2, action="输入网点名称", action_type="fill", data="自动化测试网点_浦东001",
                 expected="输入框显示文字", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']", "label:has-text('名称') + input"], element_type="input"),
        TestStep(step=3, action="选择区域", action_type="select", data="华东/上海/浦东新区",
                 expected="区域级联选择完成", selector_hint="区域选择器",
                 primary_selector="select[name='region']", fallback_selectors=["[role='combobox']:near(label:has-text('区域'))"], element_type="select"),
        TestStep(step=4, action="填写详细地址", action_type="fill", data="上海市浦东新区张江高科技园区晨晖路100号",
                 expected="地址输入框显示输入内容", selector_hint="地址输入框",
                 primary_selector="input[placeholder*='地址']", fallback_selectors=["textarea[name='address']"], element_type="input"),
        TestStep(step=5, action="填写联系人姓名", action_type="fill", data="张三",
                 expected="联系人输入框显示内容", selector_hint="联系人姓名输入框",
                 primary_selector="input[placeholder*='联系人']", fallback_selectors=["input[name='contactName']"], element_type="input"),
        TestStep(step=6, action="填写联系电话", action_type="fill", data="13800138001",
                 expected="电话输入框显示内容", selector_hint="联系电话输入框",
                 primary_selector="input[placeholder*='电话']", fallback_selectors=["input[name='contactPhone']", "input[type='tel']"], element_type="input"),
        TestStep(step=7, action="点击提交按钮", action_type="click", data="",
                 expected="显示'保存成功'提示，页面跳转到列表页", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button:has-text('保存')", "button[type='submit']"], element_type="button"),
        TestStep(step=8, action="验证列表页显示新增网点", action_type="assert_text", data="",
                 expected="列表包含'自动化测试网点_浦东001'", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="新增网点成功，列表能查到该网点记录",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="核心正向流程: 完整用户旅程，覆盖所有必填字段",
))

# -- Negative: Agent required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="不选择代理直接提交时提示必填且保存失败",
    priority="P1", preconditions="已登录系统，已进入新增网点页面",
    test_steps=[
        TestStep(step=1, action="填写网点名称", action_type="fill", data="测试网点无代理",
                 expected="名称输入正常", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="点击提交", action_type="click", data="",
                 expected="提示'请选择所属代理'或代理字段标红，提交失败", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
        TestStep(step=3, action="验证页面不跳转", action_type="assert_visible", data="",
                 expected="仍停留在新增表单页面", selector_hint="新增表单",
                 primary_selector="form", fallback_selectors=".form-container", element_type="form"),
    ],
    expected_result="代理为空时提交被拦截，显示校验提示，页面不跳转",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填字段空值校验-代理。等价类: 空值输入",
))

# -- Negative: Name required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="网点名称留空时提交失败并提示",
    priority="P1", preconditions="已登录系统，已进入新增网点页面，已选择代理",
    test_steps=[
        TestStep(step=1, action="选择所属代理", action_type="select", data="上海代理公司",
                 expected="代理选择成功", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']"], element_type="select"),
        TestStep(step=2, action="网点名称保持为空", action_type="fill", data="",
                 expected="名称输入框为空", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提示'请输入网点名称'或名称字段标红，提交失败", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="网点名称为空时提交失败，显示字段校验提示",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填字段空值校验-名称",
))

# -- Negative: Address required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="详细地址留空时提交失败并提示",
    priority="P1", preconditions="已登录系统，已进入新增网点页面，已选择代理和填写名称",
    test_steps=[
        TestStep(step=1, action="填写网点名称和选择代理", action_type="fill", data="测试网点缺地址",
                 expected="名称和代理已填写", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="地址输入框留空", action_type="fill", data="",
                 expected="地址为空", selector_hint="地址输入框",
                 primary_selector="input[placeholder*='地址']", fallback_selectors=["textarea[name='address']"], element_type="input"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提示'请输入详细地址'或地址字段标红", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="地址为空时提交失败",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填字段空值校验-地址",
))

# -- Negative: Phone format --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="联系电话输入非法格式时提交失败",
    priority="P2", preconditions="已登录系统，已进入新增网点页面，已填写所有必填字段",
    test_steps=[
        TestStep(step=1, action="填写所有必填字段", action_type="fill", data="...",
                 expected="字段正常填写", selector_hint="表单区域",
                 primary_selector="form", fallback_selectors=".form-container", element_type="form"),
        TestStep(step=2, action="输入非法联系电话", action_type="fill", data="abc123",
                 expected="电话框显示非法内容", selector_hint="联系电话输入框",
                 primary_selector="input[placeholder*='电话']", fallback_selectors=["input[name='contactPhone']"], element_type="input"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提示'请输入有效手机号'或格式错误提示", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="非法电话格式提交失败，系统给出格式校验提示",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 格式校验-电话号码。等价类: 无效格式",
))

# -- Negative: Duplicate name --
cases.append(TestCase(
    sub_function=f"{mod}-业务规则", test_item="输入已存在的网点名称时提交失败",
    priority="P1", preconditions="1. 已登录系统\n2. 已存在名为'测试网点_重复校验'的网点\n3. 已进入新增页面",
    test_steps=[
        TestStep(step=1, action="输入已存在的网点名称", action_type="fill", data="测试网点_重复校验",
                 expected="名称输入框显示重复名称", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="选择代理并填写其他必填字段", action_type="select", data="上海代理公司",
                 expected="代理选择完成", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']"], element_type="select"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提示'网点名称已存在，请更换'，提交失败", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="重复名称提交被拦截，给出明确提示",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 唯一性约束。等价类: 重复数据",
))

# -- Boundary: Name length - min --
cases.append(TestCase(
    sub_function=f"{mod}-边界值", test_item="网点名称输入1个字符时提交成功",
    priority="P2", preconditions="已登录系统，已进入新增网点页面",
    test_steps=[
        TestStep(step=1, action="输入1字符网点名称", action_type="fill", data="测",
                 expected="名称输入框显示1字符", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="选择代理并填写地址", action_type="select", data="上海代理公司",
                 expected="其他字段正常填写", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']"], element_type="select"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提交成功或提示名称过短", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="最短名称（1字符）被正确处理",
    module_path=f"示例平台/{mod}", scenario_type="boundary",
    remark="边界值: 名称最小长度（假设1字符为最小值）",
))

# -- Boundary: Name length - max --
cases.append(TestCase(
    sub_function=f"{mod}-边界值", test_item="网点名称输入超长字符时系统正确限制",
    priority="P2", preconditions="已登录系统，已进入新增网点页面",
    test_steps=[
        TestStep(step=1, action="输入51个中文字符的网点名称", action_type="fill",
                 data="这是一个超过五十个字符限制的测试网点名称用于验证前端长度校验是否生效测试测试测",
                 expected="输入框接受输入（可能截断到50字符）", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="选择代理", action_type="select", data="上海代理公司",
                 expected="代理选择完成", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']"], element_type="select"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="提交失败提示'名称最多50字符'，或自动截断后提交成功", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
    ],
    expected_result="超长名称被限制，系统不崩溃，给出合理反馈",
    module_path=f"示例平台/{mod}", scenario_type="boundary",
    remark="边界值: 名称最大长度+1（假设限制50字符）",
))

# -- Negative: XSS in name --
cases.append(TestCase(
    sub_function=f"{mod}-安全测试", test_item="输入XSS脚本标签作为网点名称时安全处理",
    priority="P2", preconditions="已登录系统，已进入新增网点页面",
    test_steps=[
        TestStep(step=1, action="输入含script标签的名称", action_type="fill",
                 data="<script>alert('xss')</script>",
                 expected="输入框接受输入", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="选择代理", action_type="select", data="上海代理公司",
                 expected="代理选择完成", selector_hint="代理选择框",
                 primary_selector="[role='combobox']", fallback_selectors=["select[name='agent']"], element_type="select"),
        TestStep(step=3, action="点击提交", action_type="click", data="",
                 expected="页面不弹窗、不报错，提交成功或被安全拦截", selector_hint="提交按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button[type='submit']"], element_type="button"),
        TestStep(step=4, action="返回列表查看", action_type="assert_text", data="",
                 expected="名称以转义文本显示，不执行脚本", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="XSS脚本被安全处理，不发生脚本注入",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="安全测试: XSS防御",
))

# -- Positive: Cancel --
cases.append(TestCase(
    sub_function=f"{mod}-取消操作", test_item="填写表单后点击取消返回列表页，数据不保存",
    priority="P2", preconditions="已登录系统，已进入新增网点页面，已填写部分字段",
    test_steps=[
        TestStep(step=1, action="填写网点名称", action_type="fill", data="临时测试网点-应丢弃",
                 expected="名称输入完成", selector_hint="网点名称输入框",
                 primary_selector="input[placeholder*='网点名称']", fallback_selectors=["input[name='siteName']"], element_type="input"),
        TestStep(step=2, action="点击取消按钮", action_type="click", data="",
                 expected="返回列表页，或弹出确认对话框", selector_hint="取消按钮",
                 primary_selector="button:has-text('取消')", fallback_selectors=["button:has-text('返回')", ".btn-cancel"], element_type="button"),
        TestStep(step=3, action="如弹出确认框，点击确认离开", action_type="click", data="",
                 expected="返回列表页", selector_hint="确认按钮",
                 primary_selector="button:has-text('确认')", fallback_selectors=["button:has-text('确定')"], element_type="button"),
        TestStep(step=4, action="验证列表不含该名称", action_type="assert_text", data="",
                 expected="列表不包含'临时测试网点-应丢弃'", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="取消后返回列表页，数据未被保存",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 取消操作",
))

# ============================================================
# Module 3: 编辑设备名称 — Edit, validate, save, cancel
# ============================================================

mod = "编辑设备名称"

# -- Positive: Edit flow --
cases.append(TestCase(
    sub_function=f"{mod}-完整流程", test_item="修改设备名称后保存成功，列表显示更新后名称",
    priority="P0", preconditions="1. 已登录系统\n2. 列表中存在设备'设备A-001'",
    test_steps=[
        TestStep(step=1, action="在列表中点击设备'设备A-001'的编辑按钮", action_type="click", data="",
                 expected="跳转到编辑页面，名称输入框回显'设备A-001'", selector_hint="编辑按钮",
                 primary_selector="button:has-text('编辑')", fallback_selectors=["a:has-text('编辑')", ".edit-btn"], element_type="button"),
        TestStep(step=2, action="验证当前名称回显", action_type="assert_value", data="",
                 expected="输入框值为'设备A-001'", selector_hint="设备名称输入框",
                 primary_selector="input[placeholder*='名称']", fallback_selectors=["input[name='deviceName']"], element_type="input"),
        TestStep(step=3, action="修改设备名称", action_type="fill", data="设备A-001-已更新V2",
                 expected="输入框内容更新", selector_hint="设备名称输入框",
                 primary_selector="input[placeholder*='名称']", fallback_selectors=["input[name='deviceName']"], element_type="input"),
        TestStep(step=4, action="点击保存按钮", action_type="click", data="",
                 expected="提示'保存成功'，返回列表页", selector_hint="保存按钮",
                 primary_selector="button:has-text('保存')", fallback_selectors=["button[type='submit']", ".btn-primary"], element_type="button"),
        TestStep(step=5, action="在列表中验证更新", action_type="assert_text", data="",
                 expected="列表显示'设备A-001-已更新V2'", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="设备名称修改成功，列表和数据同步更新",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="核心正向流程: 编辑完整用户旅程",
))

# -- Negative: Name required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="清空设备名称后保存失败并提示",
    priority="P1", preconditions="已登录系统，已进入编辑设备名称页面",
    test_steps=[
        TestStep(step=1, action="清空设备名称输入框", action_type="fill", data="",
                 expected="输入框被清空", selector_hint="设备名称输入框",
                 primary_selector="input[placeholder*='名称']", fallback_selectors=["input[name='deviceName']"], element_type="input"),
        TestStep(step=2, action="点击保存", action_type="click", data="",
                 expected="提示'设备名称不能为空'，提交失败", selector_hint="保存按钮",
                 primary_selector="button:has-text('保存')", fallback_selectors=["button[type='submit']"], element_type="button"),
        TestStep(step=3, action="验证页面不跳转", action_type="assert_visible", data="",
                 expected="仍停留在编辑页面", selector_hint="编辑表单",
                 primary_selector="form", fallback_selectors=".form-container", element_type="form"),
    ],
    expected_result="空名称提交失败，显示校验提示",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填校验-设备名称",
))

# -- Negative: Name unchanged --
cases.append(TestCase(
    sub_function=f"{mod}-业务规则", test_item="设备名称未修改直接保存仍成功",
    priority="P2", preconditions="已登录系统，已进入编辑设备名称页面，当前名称'设备B-001'",
    test_steps=[
        TestStep(step=1, action="不修改名称，直接点击保存", action_type="click", data="",
                 expected="保存成功（或提示'名称未变更'），不报错", selector_hint="保存按钮",
                 primary_selector="button:has-text('保存')", fallback_selectors=["button[type='submit']"], element_type="button"),
        TestStep(step=2, action="验证列表数据", action_type="assert_text", data="",
                 expected="设备名称仍为'设备B-001'", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="未修改名称时保存不报错，数据不变",
    module_path=f"示例平台/{mod}", scenario_type="boundary",
    remark="边界: 未变更提交",
))

# -- Positive: Cancel edit --
cases.append(TestCase(
    sub_function=f"{mod}-取消操作", test_item="修改名称后点击取消，数据不保存",
    priority="P2", preconditions="已登录系统，已进入编辑设备名称页面，当前名称为'设备C-001'",
    test_steps=[
        TestStep(step=1, action="修改名称", action_type="fill", data="设备C-临时修改",
                 expected="名称已修改", selector_hint="设备名称输入框",
                 primary_selector="input[placeholder*='名称']", fallback_selectors=["input[name='deviceName']"], element_type="input"),
        TestStep(step=2, action="点击取消按钮", action_type="click", data="",
                 expected="返回列表页", selector_hint="取消按钮",
                 primary_selector="button:has-text('取消')", fallback_selectors=["button:has-text('返回')"], element_type="button"),
        TestStep(step=3, action="验证数据未变更", action_type="assert_text", data="",
                 expected="列表中设备名称为'设备C-001'（原始值）", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="取消后名称保持原值不变",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 取消编辑不保存",
))

# ============================================================
# Module 4: 投放新设备 — Device deployment workflow
# ============================================================

mod = "投放新设备"

# -- Positive: Complete deployment --
cases.append(TestCase(
    sub_function=f"{mod}-完整流程", test_item="完整设备投放流程：查询编号→选择网点→填写地址→提交成功",
    priority="P0", preconditions="1. 已登录系统\n2. 设备编号'DEV-20240001'有效\n3. 网点列表不为空",
    test_steps=[
        TestStep(step=1, action="打开投放新设备页面", action_type="navigate", data="/投放新设备",
                 expected="页面显示投放表单", selector_hint="页面标题",
                 primary_selector="h1", fallback_selectors="[data-testid='page-title']", element_type="text"),
        TestStep(step=2, action="输入设备编号", action_type="fill", data="DEV-20240001",
                 expected="输入框显示设备编号", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=3, action="点击查询按钮", action_type="click", data="",
                 expected="查询成功，自动填充设备名称等字段", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
        TestStep(step=4, action="选择投放网点", action_type="select", data="测试网点A",
                 expected="网点选择成功，区域自动填充", selector_hint="网点选择框",
                 primary_selector="[role='combobox']:near(label:has-text('网点'))", fallback_selectors=["select[name='site']"], element_type="select"),
        TestStep(step=5, action="填写投放地址详情", action_type="fill", data="上海市浦东新区XX路100号3楼机房A区",
                 expected="地址填写成功", selector_hint="地址输入框",
                 primary_selector="input[placeholder*='地址']", fallback_selectors=["textarea[name='address']"], element_type="input"),
        TestStep(step=6, action="填写备注", action_type="fill", data="自动化测试投放_20260527",
                 expected="备注填写成功", selector_hint="备注输入框",
                 primary_selector="textarea", fallback_selectors=["input[placeholder*='备注']"], element_type="input"),
        TestStep(step=7, action="点击提交投放", action_type="click", data="",
                 expected="提交成功提示，跳转到列表页", selector_hint="提交投放按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button:has-text('投放')", "button[type='submit']"], element_type="button"),
        TestStep(step=8, action="验证列表页显示投放结果", action_type="assert_text", data="",
                 expected="列表中设备状态更新或设备数量增加", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
    ],
    expected_result="完整投放流程执行成功，设备正确关联到目标网点",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="核心正向流程: 投放完整用户旅程（8步）",
))

# -- Negative: Empty device code --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="设备编号为空时点击查询给出提示",
    priority="P1", preconditions="已登录系统，已进入投放新设备页面",
    test_steps=[
        TestStep(step=1, action="设备编号保持为空", action_type="fill", data="",
                 expected="输入框为空", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击查询按钮", action_type="click", data="",
                 expected="提示'请输入设备编号'或输入框标红", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
    ],
    expected_result="空编号查询给出合理提示，不进行无效请求",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填校验-设备编号",
))

# -- Negative: Device name required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="设备名称留空时提交失败并提示",
    priority="P1", preconditions="已登录系统，已查询有效设备编号，设备名称可编辑",
    test_steps=[
        TestStep(step=1, action="查询设备编号", action_type="fill", data="DEV-20240002",
                 expected="设备编号输入完成", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击查询", action_type="click", data="",
                 expected="设备信息回显", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
        TestStep(step=3, action="清空设备名称", action_type="fill", data="",
                 expected="名称输入框被清空", selector_hint="设备名称输入框",
                 primary_selector="input[placeholder*='设备名称']", fallback_selectors=["input[name='deviceName']"], element_type="input"),
        TestStep(step=4, action="点击提交投放", action_type="click", data="",
                 expected="提示'设备名称不能为空'", selector_hint="提交投放按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button:has-text('投放')"], element_type="button"),
    ],
    expected_result="设备名称为空时提交失败",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填校验-设备名称",
))

# -- Negative: Address required --
cases.append(TestCase(
    sub_function=f"{mod}-字段校验", test_item="投放地址留空时提交失败并提示",
    priority="P1", preconditions="已登录系统，已查询设备编号并回显信息，已选择网点",
    test_steps=[
        TestStep(step=1, action="查询设备编号并填写必要字段", action_type="fill", data="DEV-20240003",
                 expected="设备信息回显", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击查询", action_type="click", data="",
                 expected="查询成功", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
        TestStep(step=3, action="地址留空，直接提交", action_type="click", data="",
                 expected="提示'请输入投放地址'或地址字段标红", selector_hint="提交投放按钮",
                 primary_selector="button:has-text('提交')", fallback_selectors=["button:has-text('投放')"], element_type="button"),
    ],
    expected_result="地址为空时提交失败",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 必填校验-投放地址",
))

# -- Positive: Auto-fill region --
cases.append(TestCase(
    sub_function=f"{mod}-联动功能", test_item="选择网点后区域字段自动填充",
    priority="P2", preconditions="已登录系统，已进入投放新设备页面",
    test_steps=[
        TestStep(step=1, action="选择目标网点", action_type="select", data="浦东测试网点",
                 expected="网点选择成功", selector_hint="网点选择框",
                 primary_selector="[role='combobox']:near(label:has-text('网点'))", fallback_selectors=["select[name='site']"], element_type="select"),
        TestStep(step=2, action="检查区域字段", action_type="assert_value", data="",
                 expected="区域字段自动填充为该网点对应的区域（非空）", selector_hint="区域显示字段",
                 primary_selector="input[placeholder*='区域']", fallback_selectors=["[data-field='region']"], element_type="input"),
    ],
    expected_result="选择网点后区域信息自动带出，与网点所属区域一致",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向: 联动自动填充",
))

# -- Positive: Post-deployment verification --
cases.append(TestCase(
    sub_function=f"{mod}-结果验证", test_item="投放设备后网点设备数量增加1",
    priority="P2", preconditions="1. 已登录系统\n2. 已完成一次设备投放\n3. 投放前记下目标网点设备数",
    test_steps=[
        TestStep(step=1, action="返回点位管理页面", action_type="click", data="",
                 expected="页面跳转到列表页", selector_hint="返回按钮",
                 primary_selector="button:has-text('返回')", fallback_selectors=["a:has-text('点位管理')"], element_type="button"),
        TestStep(step=2, action="找到目标网点行", action_type="assert_visible", data="",
                 expected="网点行可见", selector_hint="列表数据",
                 primary_selector="tbody", fallback_selectors="[role='grid']", element_type="table"),
        TestStep(step=3, action="检查设备数量", action_type="assert_text", data="",
                 expected="设备数量比投放前增加1", selector_hint="设备数列",
                 primary_selector="td.column-device-count", fallback_selectors=["td:nth-child(5)"], element_type="text"),
    ],
    expected_result="投放后网点设备数正确递增",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向: 数据一致性验证",
))

# -- Negative: Invalid device code --
cases.append(TestCase(
    sub_function=f"{mod}-异常处理", test_item="查询不存在的设备编号时给出提示",
    priority="P2", preconditions="已登录系统，已进入投放新设备页面",
    test_steps=[
        TestStep(step=1, action="输入不存在的设备编号", action_type="fill", data="INVALID-DEV-99999",
                 expected="输入框显示编号", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击查询", action_type="click", data="",
                 expected="提示'未找到该设备'或'设备不存在'", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
    ],
    expected_result="不存在的设备编号查询给出友好提示",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="负向: 无效数据查询。等价类: 不存在的编号",
))

# -- Positive: Cancel deployment --
cases.append(TestCase(
    sub_function=f"{mod}-取消操作", test_item="填写投放信息后点击取消返回列表页",
    priority="P2", preconditions="已登录系统，已进入投放新设备页面，已填写部分信息",
    test_steps=[
        TestStep(step=1, action="填写部分投放信息", action_type="fill", data="临时数据",
                 expected="表单被填写", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击取消按钮", action_type="click", data="",
                 expected="返回列表页，投放信息不保存", selector_hint="取消按钮",
                 primary_selector="button:has-text('取消')", fallback_selectors=["button:has-text('返回')"], element_type="button"),
    ],
    expected_result="取消后返回列表页，填写的投放信息不保存",
    module_path=f"示例平台/{mod}", scenario_type="positive",
    remark="正向流程: 取消投放操作",
))

# -- Boundary: Device code with special chars --
cases.append(TestCase(
    sub_function=f"{mod}-异常处理", test_item="设备编号输入特殊字符后系统不崩溃",
    priority="P3", preconditions="已登录系统，已进入投放新设备页面",
    test_steps=[
        TestStep(step=1, action="输入含特殊字符的设备编号", action_type="fill", data="DEV'; DROP TABLE--",
                 expected="输入框接受输入", selector_hint="设备编号输入框",
                 primary_selector="input[placeholder*='编号']", fallback_selectors=["input[name='deviceCode']"], element_type="input"),
        TestStep(step=2, action="点击查询", action_type="click", data="",
                 expected="系统不报错、不崩溃，正常返回'无结果'或安全提示", selector_hint="查询按钮",
                 primary_selector="button:has-text('查询')", fallback_selectors=["button:has-text('搜索')"], element_type="button"),
    ],
    expected_result="系统对SQL注入字符做安全处理",
    module_path=f"示例平台/{mod}", scenario_type="negative",
    remark="安全测试: SQL注入防御。等价类: 恶意输入",
))

# ============================================================
# Insert all cases
# ============================================================
for case in cases:
    cid = store.insert(case)
    print(f"  [OK] {cid} | {case.priority} | {case.scenario_type:12s} | {case.test_item}")

store.close()

# Summary
from collections import Counter
prio = Counter(c.priority for c in cases)
stype = Counter(c.scenario_type for c in cases)
print(f"\n=== Summary: {len(cases)} cases ===")
print(f"Priority: {dict(prio)}")
print(f"Scenario: {dict(stype)}")
