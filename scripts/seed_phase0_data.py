"""Phase 0 - Seed POKB with login page selectors + Create 3 test cases"""
import sys
sys.path.insert(0, '.')

from src.drivers.pokb import PageObjectKB
from src.storage.case_model import TestCase, TestStep
from loguru import logger
from src.utils.logger import setup_logger

setup_logger()


def seed_pokb(pokb: PageObjectKB):
    """Populate POKB with login page selectors discovered from page exploration."""
    logger.info("=== 播种 POKB: 登录页元素选择器 ===")

    entries = [
        {
            'page_url': '/auth/login',
            'page_name': '登录页',
            'element_name': '账号选择器',
            'element_type': 'select',
            'primary_selector': '[name="selectAccount"]',
            'fallback_selectors': [
                'button[role="combobox"]',
                '#v-1-form-item',
                '[data-state]',
            ],
            'locator_strategy': 'name > role > id',
            'snapshot_anchor': '<select id="v-1-form-item" name="selectAccount" value="admin"></select>',
            'source': 'manual_exploration',
        },
        {
            'page_url': '/auth/login',
            'page_name': '登录页',
            'element_name': '用户名输入框',
            'element_type': 'input',
            'primary_selector': 'input[name="username"]',
            'fallback_selectors': [
                'input[placeholder*="用户名"]',
                '#v-3-form-item',
                'input:visible:nth-of-type(1)',
            ],
            'locator_strategy': 'name > placeholder > id',
            'snapshot_anchor': '<input id="v-3-form-item" name="username" placeholder="请输入用户名">',
            'source': 'manual_exploration',
        },
        {
            'page_url': '/auth/login',
            'page_name': '登录页',
            'element_name': '密码输入框',
            'element_type': 'input',
            'primary_selector': 'input[name="password"]',
            'fallback_selectors': [
                'input[type="password"]',
                'input[placeholder*="密码"]',
                '#v-4-form-item',
            ],
            'locator_strategy': 'name > type > id',
            'snapshot_anchor': '<input id="v-4-form-item" name="password" type="password" placeholder="密码">',
            'source': 'manual_exploration',
        },
        {
            'page_url': '/auth/login',
            'page_name': '登录页',
            'element_name': '登录按钮',
            'element_type': 'button',
            'primary_selector': 'button[aria-label="login"]',
            'fallback_selectors': [
                'button:has-text("登录")',
                'button[type="submit"]',
                'button.bg-primary',
            ],
            'locator_strategy': 'aria-label > text > type > class',
            'snapshot_anchor': '<button aria-label="login" class="... bg-primary ...">登录</button>',
            'source': 'manual_exploration',
        },
    ]

    for entry in entries:
        po_id = pokb.insert(**entry)
        logger.info(f"  ✓ {entry['element_name']:12s} → {entry['primary_selector']:40s} (po_id={po_id})")

    logger.info(f"POKB 播种完成: {len(entries)} 个页面对象")


def create_test_cases() -> list[TestCase]:
    """Create 3 core test cases for Phase 0 validation."""
    logger.info("=== 创建 3 条核心测试用例 ===")

    cases = []

    # ── Case 1: 登录页元素完整性验证 ──
    case1 = TestCase(
        case_id='TC-20260521-001',
        sub_function='登录页加载',
        test_item='登录页元素完整性验证 - 所有必要元素正常显示',
        priority='P0',
        preconditions='1. 网络连接正常\n2. 未登录状态',
        expected_result='登录页正常加载，账号选择器、用户名输入框、密码输入框、登录按钮均可见',
        module_path='智能体自动化测试平台/登录模块/登录页',
        case_type='功能测试',
        tags='冒烟测试,登录,UI验证',
        test_steps=[
            TestStep(step=1, action='打开登录页',
                    data='https://app.example.com/#/auth/login',
                    expected='显示登录表单页面',
                    selector_hint='登录页URL'),
            TestStep(step=2, action='验证账号选择器可见',
                    data='',
                    expected='账号选择器正常显示',
                    selector_hint='账号选择器'),
            TestStep(step=3, action='验证用户名输入框可见',
                    data='',
                    expected='用户名输入框正常显示',
                    selector_hint='用户名输入框'),
            TestStep(step=4, action='验证密码输入框可见',
                    data='',
                    expected='密码输入框正常显示',
                    selector_hint='密码输入框'),
            TestStep(step=5, action='验证登录按钮可见',
                    data='',
                    expected='登录按钮正常显示且可点击',
                    selector_hint='登录按钮'),
        ],
    )
    cases.append(case1)

    # ── Case 2: 空表单提交验证 ──
    case2 = TestCase(
        case_id='TC-20260521-002',
        sub_function='表单验证',
        test_item='空表单提交验证 - 不输入任何内容直接点击登录',
        priority='P1',
        preconditions='1. 网络连接正常\n2. 未登录状态\n3. 已在登录页',
        expected_result='系统提示请输入用户名或密码，不执行登录操作',
        module_path='智能体自动化测试平台/登录模块/表单验证',
        case_type='功能测试',
        tags='异常测试,登录,表单验证',
        test_steps=[
            TestStep(step=1, action='打开登录页',
                    data='https://app.example.com/#/auth/login',
                    expected='显示登录表单页面',
                    selector_hint='登录页URL'),
            TestStep(step=2, action='清空用户名输入框',
                    data='',
                    expected='用户名输入框为空',
                    selector_hint='用户名输入框'),
            TestStep(step=3, action='清空密码输入框',
                    data='',
                    expected='密码输入框为空',
                    selector_hint='密码输入框'),
            TestStep(step=4, action='点击登录按钮',
                    data='',
                    expected='显示表单验证提示信息',
                    selector_hint='登录按钮'),
        ],
    )
    cases.append(case2)

    # ── Case 3: 账号选择器交互验证 ──
    case3 = TestCase(
        case_id='TC-20260521-003',
        sub_function='账号选择',
        test_item='账号选择器交互验证 - 点击选择器展示账号列表',
        priority='P1',
        preconditions='1. 网络连接正常\n2. 未登录状态\n3. 已在登录页',
        expected_result='账号选择器可正常展开，显示可选的账号列表',
        module_path='智能体自动化测试平台/登录模块/账号选择',
        case_type='功能测试',
        tags='交互测试,登录,下拉选择',
        test_steps=[
            TestStep(step=1, action='打开登录页',
                    data='https://app.example.com/#/auth/login',
                    expected='显示登录表单页面',
                    selector_hint='登录页URL'),
            TestStep(step=2, action='点击账号选择器',
                    data='',
                    expected='账号选择器展开，显示下拉选项列表',
                    selector_hint='账号选择器'),
            TestStep(step=3, action='验证选项列表可见',
                    data='',
                    expected='下拉列表中至少有一个可选账号',
                    selector_hint='账号选择器'),
        ],
    )
    cases.append(case3)

    for c in cases:
        logger.info(f"  ✓ [{c.case_id}] {c.test_item} ({len(c.test_steps)} 步骤)")

    logger.info(f"测试用例创建完成: {len(cases)} 条")
    return cases
