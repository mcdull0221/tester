"""Seed Phase 1 demo data: 3 formal test cases + extended POKB selectors.

Creates:
- 3 formal test cases in CaseStore for the login module
- Extends POKB with additional selectors for the target SPA
- Optionally breaks a selector to demonstrate self-healing
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep
from src.drivers.pokb import PageObjectKB
from src.utils.logger import setup_logger
from loguru import logger

# ── Target app URL ──────────────────────────────────────────
BASE_URL = "http://localhost:3000/#/auth/login"
LOGIN_PAGE = "/auth/login"
MAIN_PAGE = "/dashboard"


def create_cases(store: CaseStore) -> list[str]:
    """Create 3 formal test cases and return their IDs."""
    cases = [
        TestCase(
            sub_function="登录-正常流程",
            test_item="正确账号密码登录成功并跳转首页",
            priority="P0",
            preconditions="1. 已有有效账号 test_user/test_password\n2. 处于未登录状态",
            test_steps=[
                TestStep(step=1, action="打开登录页面",
                         data=BASE_URL, expected="显示登录表单",
                         selector_hint="登录页URL"),
                TestStep(step=2, action="输入用户名",
                         data="admin", expected="用户名输入框显示admin",
                         selector_hint="用户名输入框"),
                TestStep(step=3, action="输入密码",
                         data="test_password", expected="密码输入框已填入",
                         selector_hint="密码输入框"),
                TestStep(step=4, action="点击登录按钮",
                         data="", expected="成功登录跳转首页",
                         selector_hint="登录提交按钮"),
            ],
            expected_result="页面跳转到 /dashboard，显示欢迎信息或用户菜单",
            module_path="智能体自动化测试平台/登录模块/账号密码登录",
            tags="冒烟测试,登录,核心流程",
            source_type="手动创建",
            review_status="已评审",
            case_type="功能测试",
            exec_method="web_ui",
        ),
        TestCase(
            sub_function="登录-异常流程",
            test_item="错误密码登录失败并提示错误信息",
            priority="P1",
            preconditions="1. 已打开登录页\n2. 用户名输入 admin",
            test_steps=[
                TestStep(step=1, action="打开登录页面",
                         data=BASE_URL, expected="显示登录表单",
                         selector_hint="登录页URL"),
                TestStep(step=2, action="输入用户名",
                         data="admin", expected="用户名已填入",
                         selector_hint="用户名输入框"),
                TestStep(step=3, action="输入密码",
                         data="wrongpass", expected="错误密码已填入",
                         selector_hint="密码输入框"),
                TestStep(step=4, action="点击登录按钮",
                         data="", expected="显示错误提示",
                         selector_hint="登录提交按钮"),
            ],
            expected_result="页面上显示密码错误或账号不匹配的相关提示",
            module_path="智能体自动化测试平台/登录模块/异常处理",
            tags="异常测试,登录",
            source_type="手动创建",
            review_status="已评审",
            case_type="功能测试",
            exec_method="web_ui",
        ),
        TestCase(
            sub_function="登录-表单验证",
            test_item="空表单直接提交显示表单级验证提示",
            priority="P2",
            preconditions="1. 已打开登录页\n2. 不填入任何信息",
            test_steps=[
                TestStep(step=1, action="打开登录页面",
                         data=BASE_URL, expected="显示登录表单",
                         selector_hint="登录页URL"),
                TestStep(step=2, action="直接点击登录按钮",
                         data="", expected="触发表单验证",
                         selector_hint="登录提交按钮"),
            ],
            expected_result="用户名和密码输入框显示必填验证提示",
            module_path="智能体自动化测试平台/登录模块/表单验证",
            tags="边界测试,登录,表单验证",
            source_type="手动创建",
            review_status="已评审",
            case_type="功能测试",
            exec_method="web_ui",
        ),
    ]

    inserted_ids = []
    for case in cases:
        case_id = store.insert(case)
        inserted_ids.append(case_id)
        logger.info(f"  Created: {case_id} - {case.test_item[:40]}")

    return inserted_ids


def extend_pokb(pokb: PageObjectKB):
    """Extend POKB with additional selectors for the login module."""
    entries = [
        {
            "page_url": LOGIN_PAGE,
            "page_name": "登录页",
            "element_name": "用户名输入框",
            "element_type": "input",
            "primary_selector": 'input[type="text"], input[placeholder*="用户"], '
                               'input[placeholder*="账号"], input[name="username"]',
            "fallback_selectors": [
                'input[autocomplete="username"]',
                'input:has-text("") >> nth=0',
            ],
            "locator_strategy": "placeholder > name > type",
        },
        {
            "page_url": LOGIN_PAGE,
            "page_name": "登录页",
            "element_name": "密码输入框",
            "element_type": "input",
            "primary_selector": 'input[type="password"], input[placeholder*="密码"]',
            "fallback_selectors": [
                'input[autocomplete="current-password"]',
            ],
            "locator_strategy": "type > placeholder",
        },
        {
            "page_url": LOGIN_PAGE,
            "page_name": "登录页",
            "element_name": "登录提交按钮",
            "element_type": "button",
            "primary_selector": 'button[type="submit"], button:has-text("登录"), '
                               'button:has-text("登 录"), button:has-text("Sign in")',
            "fallback_selectors": [
                'button:has-text("确定")',
                '[role="button"]:has-text("登录")',
                'input[type="submit"]',
            ],
            "locator_strategy": "type > text",
        },
        {
            "page_url": LOGIN_PAGE,
            "page_name": "登录页",
            "element_name": "账号选择下拉",
            "element_type": "select",
            "primary_selector": 'select[name="selectAccount"], '
                               '[role="combobox"]',
            "fallback_selectors": [
                'select:has(option)',
                '[aria-label*="账号"]',
            ],
            "locator_strategy": "name > role",
        },
        {
            "page_url": MAIN_PAGE,
            "page_name": "首页/仪表盘",
            "element_name": "用户菜单",
            "element_type": "button",
            "primary_selector": '[aria-label*="用户"], [aria-label*="user"], '
                               'button:has-text("admin"), .user-menu, .avatar',
            "fallback_selectors": [
                '.user-info',
                '[data-testid="user-menu"]',
            ],
            "locator_strategy": "aria-label > class",
        },
        {
            "page_url": MAIN_PAGE,
            "page_name": "首页/仪表盘",
            "element_name": "退出登录按钮",
            "element_type": "button",
            "primary_selector": 'button:has-text("退出"), button:has-text("登出"), '
                               'button:has-text("Logout")',
            "fallback_selectors": [
                '[aria-label*="退出"]',
                '.logout-btn',
            ],
            "locator_strategy": "text > aria-label",
        },
    ]

    for entry in entries:
        try:
            po_id = pokb.insert(
                page_url=entry["page_url"],
                page_name=entry["page_name"],
                element_name=entry["element_name"],
                element_type=entry["element_type"],
                primary_selector=entry["primary_selector"],
                fallback_selectors=entry["fallback_selectors"],
                locator_strategy=entry["locator_strategy"],
                bound_case_ids=[],
                source="seed_phase1_demo",
            )
            logger.info(f"  POKB: {entry['element_name']} -> po_id={po_id}")
        except Exception as e:
            logger.warning(f"  POKB skip {entry['element_name']}: {e}")


def main():
    setup_logger(level="INFO")
    db_path = "data/platform.db"

    logger.info("=" * 50)
    logger.info("Phase 1 Demo Seed Script")
    logger.info("=" * 50)

    # 1. Seed test cases
    logger.info("[1/3] Creating 3 formal test cases in CaseStore...")
    store = CaseStore(db_path)
    case_ids = create_cases(store)
    store.close()
    logger.info(f"  Done: {len(case_ids)} cases created")

    # 2. Extend POKB
    logger.info("[2/3] Extending POKB with login module selectors...")
    pokb = PageObjectKB()
    extend_pokb(pokb)
    pokb.close()

    # 3. Verify
    logger.info("[3/3] Verification...")
    store = CaseStore(db_path)
    total = store.count()
    cases = store.list_all(limit=10)
    store.close()

    logger.info(f"  CaseStore total cases: {total}")
    for c in cases:
        logger.info(f"    {c.case_id} [{c.priority}] {c.test_item[:50]}")

    pokb = PageObjectKB()
    health = pokb.get_health_summary()
    pokb.close()
    logger.info(f"  POKB entries: {health['active_entries']} active, "
                f"total heals: {health['total_heals']}")

    logger.info("=" * 50)
    logger.info("Seed complete! Run: python run.py list")
    logger.info("=" * 50)

    if total >= 3:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
