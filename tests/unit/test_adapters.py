from src.adapters.base_adapter import BaseAdapter, make_page_signature


def test_page_signature_web_numeric_id():
    sig = make_page_signature("https://example.com/order/12345", "web")
    assert sig == "web:/order/{id}"


def test_page_signature_web_uuid():
    sig = make_page_signature("https://example.com/item/550e8400-e29b-41d4-a716-446655440000", "web")
    assert sig == "web:/item/{uuid}"


def test_page_signature_web_query_string():
    sig = make_page_signature("https://example.com/search?q=test&page=1", "web")
    assert sig == "web:/search"


def test_page_signature_android():
    sig = make_page_signature("com.example.app.MainActivity", "android")
    assert sig == "android:com.example.app.MainActivity"


def test_page_signature_android_inner_class():
    sig = make_page_signature("com.example.app.MainActivity$1", "android")
    assert sig == "android:com.example.app.MainActivity"


def test_page_signature_miniprogram():
    sig = make_page_signature("/pages/index/index?id=123", "miniprogram")
    assert sig == "mp:/pages/index/index"


from src.adapters.web_adapter import WebAdapter


def test_web_adapter_platform():
    adapter = WebAdapter.__new__(WebAdapter)
    assert WebAdapter.platform.fget(adapter) == "web"


def test_web_adapter_inherits_base():
    assert issubclass(WebAdapter, BaseAdapter)


def test_web_adapter_uses_session_manager():
    """WebAdapter should use SessionManager, not launch own browser."""
    import inspect
    source = inspect.getsource(WebAdapter)
    assert "SessionManager" in source or "session_manager" in source
    assert "sync_playwright().start()" not in source  # Should NOT launch own browser
