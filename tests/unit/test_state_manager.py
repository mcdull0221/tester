import pytest
from src.core.explorer.state_manager import StateManager, SessionState

def test_record_visit():
    sm = StateManager()
    sm.record_visit("https://example.com/page1", "按钮A")
    state = sm.get_state()
    assert "https://example.com/page1" in state.visited_urls
    assert "按钮A" in state.visited_texts

def test_page_step_count():
    sm = StateManager()
    sm.record_visit("https://example.com/page1")
    sm.record_visit("https://example.com/page1")
    assert sm.get_page_step_count("https://example.com/page1") == 2

def test_is_element_visited():
    sm = StateManager()
    sm.record_visit("https://example.com/page1", "按钮A")
    assert sm.is_element_visited("按钮A") is True
    assert sm.is_element_visited("按钮B") is False

def test_should_explore_page():
    sm = StateManager()
    for _ in range(12):
        sm.record_visit("https://example.com/page1")
    assert sm.should_explore_page("https://example.com/page1", max_steps=12) is False
    assert sm.should_explore_page("https://example.com/page2", max_steps=12) is True

def test_set_current_url():
    sm = StateManager()
    sm.set_current_url("https://example.com/page1")
    state = sm.get_state()
    assert state.current_url == "https://example.com/page1"
