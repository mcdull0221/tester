"""Tests for site mapper - breadth-first site discovery."""
import pytest
from unittest.mock import MagicMock
from src.explorers.site_mapper import SiteMapper


class TestSiteMapper:
    def test_create_mapper(self):
        mapper = SiteMapper(vision_explorer=MagicMock(), action_executor=MagicMock(), knowledge_store=MagicMock())
        assert mapper is not None

    def test_discovery_queue(self):
        mapper = SiteMapper(vision_explorer=MagicMock(), action_executor=MagicMock(), knowledge_store=MagicMock())
        mapper.enqueue_url("https://example.com/list")
        mapper.enqueue_url("https://example.com/create")
        assert mapper.queue_size() == 2

    def test_no_duplicate_urls(self):
        mapper = SiteMapper(vision_explorer=MagicMock(), action_executor=MagicMock(), knowledge_store=MagicMock())
        mapper.enqueue_url("https://example.com/list")
        mapper.enqueue_url("https://example.com/list")
        assert mapper.queue_size() == 1

    def test_mark_visited(self):
        mapper = SiteMapper(vision_explorer=MagicMock(), action_executor=MagicMock(), knowledge_store=MagicMock())
        mapper.enqueue_url("https://example.com/list")
        mapper.mark_visited("https://example.com/list")
        assert mapper.is_visited("https://example.com/list") is True
        assert mapper.queue_size() == 0
