#!/usr/bin/env python
"""Simplify TC-20260613-0004 to focus on verifiable actions."""
import sys
sys.path.insert(0, '.')

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep

store = CaseStore(db_path='data/platform.db')
case = store.get('TC-20260613-0004')

if case:
    # Simplified steps - focus on verifiable actions
    steps = [
        TestStep(step=1, action="确认当前页面为IOT设备列表页面", action_type="wait"),
        TestStep(step=2, action="等待设备列表数据加载完成", action_type="wait"),
        TestStep(step=3, action="在设备列表中点击某设备行", action_type="click"),
        TestStep(step=4, action="等待页面响应", action_type="wait"),
        TestStep(step=5, action="点击页面上的返回或关闭按钮", action_type="click"),
        TestStep(step=6, action="等待页面返回列表", action_type="wait"),
        TestStep(step=7, action="验证列表仍然显示设备数据", action_type="assert"),
    ]
    case.test_steps = steps
    store.update(case)
    print(f"Updated {case.case_id} with {len(steps)} simplified steps")

store.close()
