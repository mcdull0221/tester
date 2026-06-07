"""Unit tests for POKB - Page Object Knowledge Base."""
import pytest
import tempfile
from pathlib import Path

from src.drivers.pokb import PageObjectKB


class TestPOKBBasic:
    """Basic POKB operations."""

    @pytest.fixture
    def pokb(self):
        """Create a POKB with a temp database."""
        import sqlite3
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        kb = PageObjectKB(db_path=tmp.name)
        yield kb
        kb.close()
        Path(tmp.name).unlink(missing_ok=True)

    def test_insert_and_get_selector(self, pokb):
        po_id = pokb.insert(
            page_url="/auth/login",
            page_name="登录页",
            element_name="用户名输入框",
            element_type="input",
            primary_selector='input[name="username"]',
            fallback_selectors=['input[type="text"]'],
            locator_strategy="name > type",
            bound_case_ids=["TC-001"],
            source="test",
        )

        assert po_id.startswith("PO-")

        result = pokb.get_selector("/auth/login", "用户名输入框")
        assert result is not None
        assert result["element_name"] == "用户名输入框"
        assert result["primary_selector"] == 'input[name="username"]'
        assert 'input[type="text"]' in result["fallback_selectors"]

    def test_get_selector_nonexistent(self, pokb):
        result = pokb.get_selector("/nonexistent", "nonexistent_element")
        assert result is None

    def test_get_selector_different_page(self, pokb):
        pokb.insert(
            page_url="/page-a",
            page_name="页面A",
            element_name="按钮X",
            element_type="button",
            primary_selector='button#xa',
            fallback_selectors=[],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )

        # Same element name but different page should not match
        result = pokb.get_selector("/page-b", "按钮X")
        assert result is None

    def test_mark_validated(self, pokb):
        po_id = pokb.insert(
            page_url="/page",
            page_name="页面",
            element_name="元素",
            element_type="button",
            primary_selector="button#test",
            fallback_selectors=[],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )

        pokb.mark_validated(po_id)
        # Verify by checking health summary
        health = pokb.get_health_summary()
        assert health["never_validated"] == 0

    def test_batch_insert(self, pokb):
        entries = [
            {
                "page_url": "/page/1",
                "page_name": "页面1",
                "element_name": "元素A",
                "element_type": "button",
                "primary_selector": "button#a",
                "fallback_selectors": [],
                "locator_strategy": "id",
                "source": "test",
            },
            {
                "page_url": "/page/1",
                "page_name": "页面1",
                "element_name": "元素B",
                "element_type": "input",
                "primary_selector": "input#b",
                "fallback_selectors": [],
                "locator_strategy": "id",
                "source": "test",
            },
        ]

        ids = pokb.batch_insert(entries)
        assert len(ids) == 2
        health = pokb.get_health_summary()
        assert health["active_entries"] >= 2

    def test_deactivate_and_reactivate(self, pokb):
        po_id = pokb.insert(
            page_url="/page",
            page_name="页面",
            element_name="元素D",
            element_type="button",
            primary_selector="button#d",
            fallback_selectors=[],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )

        result = pokb.deactivate(po_id)
        assert result is True

        # Deactivated element should not be found
        result = pokb.get_selector("/page", "元素D")
        assert result is None

        result = pokb.reactivate(po_id)
        assert result is True

        result = pokb.get_selector("/page", "元素D")
        assert result is not None

    def test_get_expired_returns_null_validated(self, pokb):
        """Entries with NULL last_validated_at ARE considered expired (never validated)."""
        pokb.insert(
            page_url="/page",
            page_name="页面",
            element_name="新元素",
            element_type="button",
            primary_selector="button#new",
            fallback_selectors=[],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )

        # New entries with NULL last_validated_at match the "expired" criteria
        expired = pokb.get_expired(days=365)
        assert len(expired) >= 1  # Should include the never-validated entry

    def test_get_expired_validated_not_expired(self, pokb):
        """Validated entries should NOT be expired with a large threshold."""
        po_id = pokb.insert(
            page_url="/page",
            page_name="页面",
            element_name="已验证元素",
            element_type="button",
            primary_selector="button#validated",
            fallback_selectors=[],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )
        pokb.mark_validated(po_id)

        expired = pokb.get_expired(days=30)
        # This specific entry should NOT be in the expired list
        expired_ids = [e["po_id"] for e in expired]
        assert po_id not in expired_ids

    def test_get_health_summary(self, pokb):
        # Insert some entries
        for i in range(3):
            pokb.insert(
                page_url=f"/page/{i}",
                page_name=f"页面{i}",
                element_name=f"元素{i}",
                element_type="button",
                primary_selector=f"button#{i}",
                fallback_selectors=[],
                locator_strategy="id",
                bound_case_ids=[],
                source="test",
            )

        health = pokb.get_health_summary()
        assert "active_entries" in health
        assert "total_heals" in health
        assert "never_validated" in health
        assert health["active_entries"] >= 3

    def test_update_selector_heal(self, pokb):
        po_id = pokb.insert(
            page_url="/page",
            page_name="页面",
            element_name="自愈元素",
            element_type="button",
            primary_selector="button#old",
            fallback_selectors=["button#fallback1"],
            locator_strategy="id",
            bound_case_ids=[],
            source="test",
        )

        pokb.update_selector(po_id, new_primary="button#new", heal_source=True)
        result = pokb.get_selector("/page", "自愈元素")
        assert result["primary_selector"] == "button#new"
        # Heal count should increment
        health = pokb.get_health_summary()
        assert health["total_heals"] >= 1

    def test_close_connection(self, pokb):
        # Just verify close doesn't raise
        pokb.close()
        # Second close should be safe
        pokb.close()
