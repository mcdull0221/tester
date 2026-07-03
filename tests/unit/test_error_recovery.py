import pytest
from src.core.explorer.error_recovery import ErrorRecovery, RecoveryAction

def test_recover_element_not_found():
    er = ErrorRecovery()
    action = er.recover("element_not_found", {"retry_count": 0})
    assert action.type == "retry"
    assert action.action == "wait_and_retry"

def test_recover_element_not_found_max_retries():
    er = ErrorRecovery()
    action = er.recover("element_not_found", {"retry_count": 2})
    assert action.type == "fallback"
    assert action.target == "skip_element"

def test_recover_auth_expired():
    er = ErrorRecovery()
    action = er.recover("auth_expired", {"retry_count": 0})
    assert action.type == "retry"
    assert action.action == "auto_login"

def test_recover_unknown_error():
    er = ErrorRecovery()
    action = er.recover("unknown_error_type", {"retry_count": 0})
    assert action.type == "skip"

def test_recover_confirmation_dialog():
    er = ErrorRecovery()
    action = er.recover("confirmation_dialog", {"retry_count": 0})
    assert action.type == "retry"
    assert action.action == "check_context"
