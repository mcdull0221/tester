from src.adapters.base_adapter import make_page_signature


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
