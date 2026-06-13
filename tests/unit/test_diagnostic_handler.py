"""Tests for DiagnosticHandler."""
import pytest
from src.explorers.diagnostic_handler import DiagnosticHandler


class TestDiagnosticHandler:
    def test_initialization(self):
        handler = DiagnosticHandler()
        assert handler is not None

    def test_diagnose_timeout(self):
        handler = DiagnosticHandler()
        diagnosis = handler.diagnose("TimeoutError: Page loading timeout")
        assert diagnosis["root_cause"] == "timeout"
        assert "超时" in diagnosis["suggestion"]

    def test_diagnose_selector_not_found(self):
        handler = DiagnosticHandler()
        diagnosis = handler.diagnose("Selector not found: button.submit")
        assert diagnosis["root_cause"] == "selector_not_found"
        assert "选择器" in diagnosis["suggestion"]

    def test_diagnose_login_required(self):
        handler = DiagnosticHandler()
        diagnosis = handler.diagnose("Page redirected to /auth/login")
        assert diagnosis["root_cause"] == "login_required"

    def test_diagnose_unknown(self):
        handler = DiagnosticHandler()
        diagnosis = handler.diagnose("Some random error message")
        assert diagnosis["root_cause"] == "unknown"
