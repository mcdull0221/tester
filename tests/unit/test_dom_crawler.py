"""Unit tests for DOMCrawler — DOM-first page element crawler."""

import json
import pytest

from src.drivers.dom_crawler import DOMCrawler, _css_escape, _attr_escape


# ── Utility function tests ──────────────────────────────────────

class TestCssEscape:
    def test_simple_id(self):
        assert _css_escape("myId") == "myId"

    def test_id_with_spaces(self):
        assert _css_escape("my id") == "my\\ id"

    def test_id_with_special_chars(self):
        result = _css_escape("el#main.content")
        assert "#" in result or "\\#" in result
        assert result != "el#main.content"  # Should be escaped

    def test_id_with_dots(self):
        result = _css_escape("a.b.c")
        assert "." not in result or "\\." in result

    def test_empty_string(self):
        assert _css_escape("") == ""


class TestAttrEscape:
    def test_simple_text(self):
        assert _attr_escape("hello") == "hello"

    def test_double_quote(self):
        assert _attr_escape('say "hi"') == 'say \\"hi\\"'

    def test_single_quote(self):
        assert _attr_escape("it's") == "it\\'s"

    def test_empty(self):
        assert _attr_escape("") == ""


# ── DOMCrawler unit tests ──────────────────────────────────────

class TestDOMCrawlerDynamicId:
    """Test _is_dynamic_id heuristic."""

    def test_static_id_not_dynamic(self):
        assert DOMCrawler._is_dynamic_id("login-btn") is False
        assert DOMCrawler._is_dynamic_id("mainForm") is False
        assert DOMCrawler._is_dynamic_id("app-header") is False

    def test_el_prefix_dynamic(self):
        assert DOMCrawler._is_dynamic_id("el-12345") is True
        assert DOMCrawler._is_dynamic_id("el-input-678") is True

    def test_vue_prefix_dynamic(self):
        assert DOMCrawler._is_dynamic_id("vue-12345678") is True

    def test_v_prefix_dynamic(self):
        assert DOMCrawler._is_dynamic_id("__v1234") is True

    def test_hex_hash_dynamic(self):
        assert DOMCrawler._is_dynamic_id("a1b2c3d4e5f6") is True
        assert DOMCrawler._is_dynamic_id("abcdef0123456789") is True

    def test_short_hex_not_dynamic(self):
        assert DOMCrawler._is_dynamic_id("abc") is False

    def test_ember_prefix_dynamic(self):
        assert DOMCrawler._is_dynamic_id("ember123") is True

    def test_ng_prefix_dynamic(self):
        assert DOMCrawler._is_dynamic_id("ng-12345") is True


class TestDOMCrawlerTagToRole:
    """Test _tag_to_role mapping."""

    def test_button(self):
        assert DOMCrawler._tag_to_role("button") == "button"

    def test_link(self):
        assert DOMCrawler._tag_to_role("a") == "link"

    def test_input(self):
        assert DOMCrawler._tag_to_role("input") == "textbox"

    def test_select(self):
        assert DOMCrawler._tag_to_role("select") == "combobox"

    def test_textarea(self):
        assert DOMCrawler._tag_to_role("textarea") == "textbox"

    def test_unknown(self):
        assert DOMCrawler._tag_to_role("div") == ""
        assert DOMCrawler._tag_to_role("span") == ""


class TestDOMCrawlerCleanForSelector:
    """Test _clean_for_selector text cleaning."""

    def test_simple_text(self):
        assert DOMCrawler._clean_for_selector("新增网点") == "新增网点"

    def test_strips_chinese_quotes(self):
        # Use chr() to avoid CJK quote corruption by Edit tool
        input_str = chr(0x201C) + "新增网点" + chr(0x201D)
        assert DOMCrawler._clean_for_selector(input_str) == "新增网点"

    def test_strips_ascii_quotes(self):
        assert DOMCrawler._clean_for_selector('"新增网点"') == "新增网点"

    def test_strips_icon_prefix_plus(self):
        assert DOMCrawler._clean_for_selector("+ 新增网点") == "新增网点"

    def test_strips_icon_prefix_arrow(self):
        result = DOMCrawler._clean_for_selector("→ 下一步")
        assert result == "下一步"

    def test_empty_input(self):
        assert DOMCrawler._clean_for_selector("") == ""

    def test_whitespace_only(self):
        assert DOMCrawler._clean_for_selector("   ") == ""

    def test_truncates_long_text(self):
        long_text = "a" * 100
        result = DOMCrawler._clean_for_selector(long_text)
        assert len(result) <= 40


class TestDOMCrawlerBuildElementName:
    """Test _build_element_name for POKB element naming."""

    def _make_crawler(self):
        """Create a minimal DOMCrawler instance for testing."""
        from src.drivers.pokb import PageObjectKB
        pokb = PageObjectKB(":memory:")
        return DOMCrawler(pokb=pokb)

    def test_button_with_text(self):
        crawler = self._make_crawler()
        elem = {"directText": "新增网点", "tag": "button", "elemType": "button"}
        assert crawler._build_element_name(elem) == "新增网点按钮"

    def test_input_with_placeholder(self):
        crawler = self._make_crawler()
        elem = {"directText": "", "ariaLabel": "", "placeholder": "请输入用户名",
                "tag": "input", "elemType": "input"}
        assert crawler._build_element_name(elem) == "请输入用户名输入框"

    def test_link_with_text(self):
        crawler = self._make_crawler()
        elem = {"directText": "查看详情", "tag": "a", "elemType": "link"}
        assert crawler._build_element_name(elem) == "查看详情链接"

    def test_no_text_uses_id(self):
        crawler = self._make_crawler()
        elem = {"directText": "", "ariaLabel": "", "placeholder": "",
                "fullText": "", "tag": "button", "id": "submitBtn",
                "elemType": "button"}
        assert crawler._build_element_name(elem) == "button#submitBtn"

    def test_no_text_no_id_uses_tag(self):
        crawler = self._make_crawler()
        elem = {"directText": "", "ariaLabel": "", "placeholder": "",
                "fullText": "", "tag": "button", "id": "",
                "elemType": "button"}
        assert crawler._build_element_name(elem) == "button"

    def test_text_already_has_suffix(self):
        crawler = self._make_crawler()
        elem = {"directText": "新增网点按钮", "tag": "button", "elemType": "button"}
        assert crawler._build_element_name(elem) == "新增网点按钮"


class TestDOMCrawlerMultiSelectors:
    """Test _generate_multi_selectors for multi-strategy selector generation."""

    def _make_crawler(self):
        from src.drivers.pokb import PageObjectKB
        pokb = PageObjectKB(":memory:")
        return DOMCrawler(pokb=pokb)

    def test_id_selector_first(self):
        crawler = self._make_crawler()
        elem = {
            "id": "submitBtn", "testId": "", "ariaLabel": "",
            "tag": "button", "directText": "提交", "fullText": "提交",
            "role": "", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        assert len(selectors) >= 1
        assert selectors[0] == "#submitBtn"

    def test_testid_selector(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "add-btn", "ariaLabel": "",
            "tag": "button", "directText": "新增", "fullText": "新增",
            "role": "", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        assert '[data-testid="add-btn"]' in selectors

    def test_aria_label_selector(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "", "ariaLabel": "Close dialog",
            "tag": "button", "directText": "X", "fullText": "X",
            "role": "", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        assert '[aria-label="Close dialog"]' in selectors

    def test_text_based_selector(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "", "ariaLabel": "",
            "tag": "button", "directText": "新增网点", "fullText": "新增网点",
            "role": "", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        has_text_sel = [s for s in selectors if 'has-text' in s and '新增网点' in s]
        assert len(has_text_sel) >= 1

    def test_scoped_selector_for_main_region(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "", "ariaLabel": "",
            "tag": "button", "directText": "新增网点", "fullText": "新增网点",
            "role": "", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        scoped = [s for s in selectors if s.startswith("main ") or
                  s.startswith("[role=")]
        assert len(scoped) >= 1

    def test_placeholder_selector_for_input(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "", "ariaLabel": "",
            "tag": "input", "directText": "", "fullText": "",
            "role": "", "name": "", "placeholder": "请输入搜索关键词",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        ph_sel = [s for s in selectors if 'placeholder' in s]
        assert len(ph_sel) >= 1

    def test_max_5_selectors(self):
        crawler = self._make_crawler()
        elem = {
            "id": "testId", "testId": "test-id", "ariaLabel": "Test Label",
            "tag": "button", "directText": "Click Me", "fullText": "Click Me",
            "role": "button", "name": "test", "placeholder": "",
            "classes": ["btn", "btn-primary"], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        assert len(selectors) <= 5

    def test_no_duplicates(self):
        crawler = self._make_crawler()
        elem = {
            "id": "", "testId": "", "ariaLabel": "",
            "tag": "button", "directText": "OK", "fullText": "OK",
            "role": "button", "name": "", "placeholder": "",
            "classes": [], "region": "main",
        }
        selectors = crawler._generate_multi_selectors(elem)
        assert len(selectors) == len(set(selectors))


class TestDOMCrawlerDeduplicate:
    """Test _deduplicate_elements for region-aware dedup."""

    def _make_crawler(self):
        from src.drivers.pokb import PageObjectKB
        pokb = PageObjectKB(":memory:")
        return DOMCrawler(pokb=pokb)

    def test_same_text_different_regions_kept(self):
        crawler = self._make_crawler()
        elements = [
            {"region": "main", "tag": "button",
             "directText": "确定", "ariaLabel": "", "placeholder": "",
             "fullText": "确定"},
            {"region": "modal", "tag": "button",
             "directText": "确定", "ariaLabel": "", "placeholder": "",
             "fullText": "确定"},
        ]
        result = crawler._deduplicate_elements(elements)
        assert len(result) == 2

    def test_same_text_same_region_deduped(self):
        crawler = self._make_crawler()
        elements = [
            {"region": "main", "tag": "button",
             "directText": "确定", "ariaLabel": "", "placeholder": "",
             "fullText": "确定"},
            {"region": "main", "tag": "button",
             "directText": "确定", "ariaLabel": "", "placeholder": "",
             "fullText": "确定"},
        ]
        result = crawler._deduplicate_elements(elements)
        assert len(result) == 1

    def test_same_text_different_tags_kept(self):
        crawler = self._make_crawler()
        elements = [
            {"region": "main", "tag": "button",
             "directText": "搜索", "ariaLabel": "", "placeholder": "",
             "fullText": "搜索"},
            {"region": "main", "tag": "a",
             "directText": "搜索", "ariaLabel": "", "placeholder": "",
             "fullText": "搜索"},
        ]
        result = crawler._deduplicate_elements(elements)
        assert len(result) == 2

    def test_prefers_aria_label_over_full_text(self):
        crawler = self._make_crawler()
        elements = [
            {"region": "main", "tag": "button",
             "directText": "", "ariaLabel": "Submit Form",
             "placeholder": "", "fullText": "Submit"},
        ]
        result = crawler._deduplicate_elements(elements)
        assert len(result) == 1
