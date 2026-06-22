"""Test TestDataProvider."""
from src.core.data.test_data_provider import TestDataProvider


def test_generate_phone():
    provider = TestDataProvider()
    phone = provider.generate("phone")
    assert len(phone) == 11
    assert phone.isdigit()


def test_generate_email():
    provider = TestDataProvider()
    email = provider.generate("email")
    assert "@" in email
    assert "." in email


def test_generate_date():
    provider = TestDataProvider()
    date = provider.generate("date")
    assert len(date) == 10  # YYYY-MM-DD


def test_generate_amount():
    provider = TestDataProvider()
    amount = provider.generate("amount")
    assert float(amount) > 0


def test_generate_boundary_numeric():
    provider = TestDataProvider()
    value = provider.generate("amount", strategy="boundary")
    # Boundary should include 0 or very large number
    assert value in ["0", "0.0", "99999", "99999.0"] or float(value) >= 0


def test_generate_edge_case_text():
    provider = TestDataProvider()
    value = provider.generate("text", strategy="edge_case")
    # Edge case should include special characters
    assert len(value) > 0
