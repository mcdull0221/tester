#!/usr/bin/env python
"""Fix TC-20260613-0004 - improve step descriptions."""
import sys
sys.path.insert(0, '.')

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep

store = CaseStore(db_path='data/platform.db')
case = store.get('TC-20260613-0004')

if case:
    # Update steps with clearer descriptions
    steps = [
        TestStep(step=1, action="确认当前页面为IOT设备列表页面", action_type="wait"),
        TestStep(step=2, action="点击左侧菜单中的设备中心选项，展开子菜单", action_type="click"),
        TestStep(step=3, action="点击子菜单中的IOT设备列表选项", action_type="click"),
        TestStep(step=4, action="等待设备列表数据加载完成", action_type="wait"),
        TestStep(step=5, action="在设备列表中点击某设备的查看详情按钮", action_type="click"),
        TestStep(step=6, action="验证当前页面显示设备详情信息", action_type="assert"),
        TestStep(step=7, action="点击返回按钮，回到IOT设备列表页面", action_type="click"),
    ]
    case.test_steps = steps
    store.update(case)
    print(f"Updated {case.case_id} with {len(steps)} steps")

store.close()
