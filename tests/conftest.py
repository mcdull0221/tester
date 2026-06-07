"""Shared test fixtures for the testing platform."""
import os
import pytest
from pathlib import Path
from datetime import datetime, timezone

from src.storage.case_model import TestCase, TestStep


def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers", "e2e_ai: AI end-to-end tests (requires DEEPSEEK_E2E_TEST=true)"
    )


@pytest.fixture
def temp_db(tmp_path):
    """Create a temporary SQLite database path for testing."""
    db_path = tmp_path / "test_platform.db"
    return str(db_path)


@pytest.fixture
def temp_db_doc(tmp_path):
    """Create a temporary SQLite database path for DocIndexStore testing."""
    db_path = tmp_path / "test_doc_index.db"
    return str(db_path)


@pytest.fixture
def temp_pokb_db(tmp_path):
    """Create a temporary SQLite database path for POKB testing."""
    db_path = tmp_path / "test_pokb.db"
    return str(db_path)


@pytest.fixture
def sample_case():
    """Return a minimal valid TestCase for testing."""
    return TestCase(
        case_id="TC-TEST-001",
        sub_function="登录测试",
        test_item="验证正确账号密码登录成功",
        priority="P0",
        preconditions="1. 已有测试账号\n2. 未登录状态",
        test_steps=[
            TestStep(step=1, action="打开登录页",
                    data="https://example.com/login", expected="显示登录表单",
                    selector_hint="登录页URL"),
            TestStep(step=2, action="输入用户名",
                    data="admin", expected="用户名已填入",
                    selector_hint="用户名输入框"),
            TestStep(step=3, action="输入密码",
                    data="123456", expected="密码已填入",
                    selector_hint="密码输入框"),
            TestStep(step=4, action="点击登录按钮",
                    data="", expected="跳转到首页",
                    selector_hint="登录按钮"),
        ],
        expected_result="成功登录并跳转到首页",
    )


@pytest.fixture
def sample_cases():
    """Return a list of 3 sample TestCases."""
    return [
        TestCase(
            case_id="TC-SAMPLE-001",
            sub_function="登录-正常流程",
            test_item="正确账号密码登录",
            priority="P0",
            preconditions="已有测试账号",
            test_steps=[TestStep(step=1, action="点击登录", expected="登录成功")],
            expected_result="登录成功跳转首页",
            module_path="智能体自动化测试平台/登录模块/账号密码登录",
            tags="冒烟测试,登录",
        ),
        TestCase(
            case_id="TC-SAMPLE-002",
            sub_function="登录-异常流程",
            test_item="错误密码登录失败",
            priority="P1",
            preconditions="已有测试账号",
            test_steps=[TestStep(step=1, action="输入错误密码", data="wrong")],
            expected_result="提示密码错误",
            module_path="智能体自动化测试平台/登录模块/异常处理",
            tags="异常测试,登录",
        ),
        TestCase(
            case_id="TC-SAMPLE-003",
            sub_function="登录-边界条件",
            test_item="空表单提交验证",
            priority="P2",
            preconditions="未登录状态",
            test_steps=[TestStep(step=1, action="直接点击登录")],
            expected_result="显示表单验证提示",
            module_path="智能体自动化测试平台/登录模块/表单验证",
            tags="边界测试,登录",
        ),
    ]
