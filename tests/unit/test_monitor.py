"""Tests for ExplorationMonitor."""
import pytest
from src.explorers.monitor import ExplorationMonitor


class TestExplorationMonitor:
    def test_initialization(self):
        monitor = ExplorationMonitor()
        assert monitor is not None

    def test_record_baseline(self):
        monitor = ExplorationMonitor()
        baseline = {"pages": 5, "elements": 50, "scenarios": 10}
        monitor.record_baseline("https://example.com", baseline)
        assert "https://example.com" in monitor.baselines

    def test_detect_changes(self):
        monitor = ExplorationMonitor()
        monitor.record_baseline("https://example.com", {"pages": 5, "elements": 50})
        current = {"pages": 6, "elements": 55}
        changes = monitor.detect_changes("https://example.com", current)
        assert len(changes) > 0

    def test_detect_no_changes(self):
        monitor = ExplorationMonitor()
        monitor.record_baseline("https://example.com", {"pages": 5, "elements": 50})
        current = {"pages": 5, "elements": 50}
        changes = monitor.detect_changes("https://example.com", current)
        assert len(changes) == 0


class TestExplorationMonitorScheduling:
    def test_schedule_patrol(self):
        monitor = ExplorationMonitor()
        monitor.schedule_patrol("https://example.com", interval_hours=24)
        assert "https://example.com" in monitor.scheduled_patrols

    def test_should_run_patrol(self):
        monitor = ExplorationMonitor()
        monitor.schedule_patrol("https://example.com", interval_hours=24)
        assert monitor.should_run_patrol("https://example.com") is True

    def test_record_patrol_run(self):
        monitor = ExplorationMonitor()
        monitor.schedule_patrol("https://example.com", interval_hours=24)
        monitor.record_patrol_run("https://example.com")
        assert monitor.scheduled_patrols["https://example.com"]["last_run"] is not None
