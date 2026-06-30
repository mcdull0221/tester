"""Tests for ExperienceStore — 经验存储层。"""
import os, sys, json
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore


@pytest.fixture
def store():
    db = "data/test_experience.db"
    if os.path.exists(db):
        os.remove(db)
    s = ExperienceStore(db)
    yield s
    s.close()
    if os.path.exists(db):
        os.remove(db)


def test_save_and_get_rule(store):
    rule_id = store.save_rule(
        rule_type="path_pattern",
        page_pattern="list_page",
        description="列表页最佳操作: 点击详情→筛选→搜索",
        action_sequence=json.dumps([
            {"instruction": "点击详情", "success_rate": 0.9, "count": 10},
            {"instruction": "筛选下拉", "success_rate": 0.8, "count": 8},
        ]),
        source_paths="path_001,path_002",
    )
    assert rule_id > 0

    rules = store.get_rules_for_page("list_page")
    assert len(rules) >= 1
    assert rules[0]["description"] == "列表页最佳操作: 点击详情→筛选→搜索"
    assert rules[0]["success_rate"] == 0.0


def test_save_and_get_defect_pattern(store):
    pid = store.save_defect_pattern(
        pattern_name="空列表白屏",
        symptom="列表页加载后显示空白区域",
        trigger_condition="list_page + 网络慢",
        severity="P1",
        sample_urls="https://test.com/list",
    )
    assert pid > 0

    patterns = store.get_defect_patterns_for_page("list_page")
    assert len(patterns) >= 1
    assert patterns[0]["pattern_name"] == "空列表白屏"


def test_save_experience_summary(store):
    sid = store.save_experience_summary(
        path_id="path_001",
        summary="探索了3个页面，发现2个缺陷",
        success_paths=json.dumps(["详情页→标签切换"]),
        failure_patterns=json.dumps(["搜索框无响应"]),
        lessons_learned=json.dumps(["列表页需要先筛选再搜索"]),
        quality_score=0.75,
    )
    assert sid > 0


def test_save_and_get_metric(store):
    store.save_metric("2026-06-30", "efficiency", 0.6, "web")
    store.save_metric("2026-06-30", "reuse_rate", 0.3, "web")
    store.save_metric("2026-07-01", "efficiency", 0.7, "web")

    trend = store.get_metric_trend("efficiency", days=7)
    assert len(trend) == 2
    assert trend[0]["metric_value"] <= trend[1]["metric_value"]


def test_rule_hit_count_increment(store):
    store.save_rule("action_sequence", "form_page", "表单操作", "[]")
    store.increment_rule_hit("form_page")
    store.increment_rule_hit("form_page")
    rules = store.get_rules_for_page("form_page")
    assert rules[0]["hit_count"] == 2


def test_close_and_reopen(store):
    store.save_rule("path_pattern", "test_page", "test desc", "[]")
    store.close()
