"""Test RequirementAggregator."""
from src.inputs.requirement_aggregator import RequirementAggregator


def test_aggregator_collect_empty():
    agg = RequirementAggregator()
    result = agg.collect([])
    assert result["ui_elements"] == []
    assert result["functional_points"] == []


def test_aggregator_collect_document():
    agg = RequirementAggregator()
    result = agg.collect([
        {"type": "document", "content": "用户可以搜索商品\n用户可以下单购买"},
    ])
    assert len(result["functional_points"]) > 0


def test_aggregator_merges_multiple_sources():
    agg = RequirementAggregator()
    result = agg.collect([
        {"type": "document", "content": "功能点1：搜索商品"},
        {"type": "document", "content": "功能点2：下单购买"},
    ])
    assert len(result["functional_points"]) >= 2
