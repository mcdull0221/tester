"""Unit tests for DefectLoopEngine — defect lifecycle orchestration."""

import pytest
from src.engines.defect_loop import DefectLoopEngine


class TestDefectLoopEngine:
    """Tests for DefectLoopEngine."""

    def test_init(self):
        engine = DefectLoopEngine()
        assert engine is not None

    def test_init_with_db_path(self):
        engine = DefectLoopEngine(db_path=":memory:")
        assert engine._db_path == ":memory:"

    def test_handle_failure_no_diagnosis_data(self):
        """When exec record doesn't exist, no defect created."""
        engine = DefectLoopEngine(db_path=":memory:")
        result = engine.handle_failure(
            case_id="TC-001",
            exec_id="EXEC-NONEXISTENT",
            fail_reason="test failure",
        )
        # Without a real DB, diagnosis can't find the record
        # The engine should handle this gracefully
        assert result is None

    def test_handle_failure_simple_creates_defect(self):
        """handle_failure_simple should attempt defect creation.
        With :memory: DB, DefectStore auto-creates schema on insert,
        so a defect may actually be created successfully."""
        engine = DefectLoopEngine(db_path=":memory:")
        result = engine.handle_failure_simple(
            case_id="TC-001",
            exec_id="EXEC-001",
            case_title="Test Case",
            fail_reason="Something broke",
        )
        # With an in-memory DB that auto-creates schema, a defect IS created.
        # This verifies the pipeline doesn't crash.
        assert result is not None
        assert result["case_id"] == "TC-001"
        assert result["exec_id"] == "EXEC-001"

    def test_handle_fix_nonexistent_defect(self):
        """When defect doesn't exist, handle_fix returns rejection."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch(
            "src.engines.defect_loop.get_notification_config",
            return_value={"on_bug_created": False, "on_bug_resolved": False,
                          "on_acceptance_complete": False},
        ):
            result = engine.handle_fix("BUG-NONEXISTENT")
        assert isinstance(result, dict)
        assert result["bug_id"] == "BUG-NONEXISTENT"
        assert "action_taken" in result

    def test_handle_failure_simple_with_minimal_args(self):
        """handle_failure_simple should work with minimal arguments."""
        engine = DefectLoopEngine(db_path=":memory:")
        result = engine.handle_failure_simple(
            case_id="TC-MINIMAL",
            exec_id="EXEC-MINIMAL",
        )
        assert result is not None
        assert result["case_id"] == "TC-MINIMAL"

    def test_handle_failure_simple_defect_store_error(self):
        """When DefectStore fails, handle_failure_simple returns None."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch(
            "src.storage.defect_store.DefectStore.insert",
            side_effect=RuntimeError("DB error"),
        ):
            result = engine.handle_failure_simple(
                case_id="TC-ERR",
                exec_id="EXEC-ERR",
                case_title="Error Case",
                fail_reason="boom",
            )
            assert result is None

    def test_handle_failure_diagnosis_returns_none(self):
        """When diagnosis returns None (no data), handle_failure returns None."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch.object(
            engine, "_run_diagnosis",
            return_value=None,
        ):
            result = engine.handle_failure(
                case_id="TC-DIAG-NONE",
                exec_id="EXEC-DIAG-NONE",
                fail_reason="test",
            )
            assert result is None

    def test_handle_failure_not_a_bug(self):
        """When diagnosis says not a bug, no defect created."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        diagnosis_mock = mock.MagicMock()
        diagnosis_mock.is_bug = False
        diagnosis_mock.should_create_defect = False
        diagnosis_mock.root_cause = "超时"
        diagnosis_mock.suggestion = "retry"
        with mock.patch.object(
            engine, "_run_diagnosis",
            return_value=diagnosis_mock,
        ):
            result = engine.handle_failure(
                case_id="TC-NOT-BUG",
                exec_id="EXEC-NOT-BUG",
                fail_reason="timeout",
            )
            assert result is None

    def test_handle_failure_diagnosis_none_result(self):
        """When diagnosis returns None, engine handles gracefully."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch.object(
            engine, "_run_diagnosis",
            return_value=None,
        ):
            result = engine.handle_failure(
                case_id="TC-DIAG-NIL",
                exec_id="EXEC-DIAG-NIL",
                fail_reason="test",
            )
            assert result is None

    def test_create_defect_exception_returns_none(self):
        """When DefectStore.insert fails, _create_defect returns None."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        diagnosis_mock = mock.MagicMock()
        diagnosis_mock.root_cause = "选择器失效"
        diagnosis_mock.suggestion = "fix it"
        with mock.patch(
            "src.storage.defect_store.DefectStore.insert",
            side_effect=RuntimeError("Insert failed"),
        ):
            result = engine._create_defect(
                case_id="TC-X",
                exec_id="EXEC-X",
                fail_reason="fail",
                module_path="登录",
                priority="P0",
                diagnosis=diagnosis_mock,
            )
            assert result is None

    def test_push_to_tapd_handles_error(self):
        """_push_to_tapd should not raise on TAPD errors."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch(
            "src.integrations.tapd_sync.TapdSyncService.push_to_tapd",
            side_effect=RuntimeError("TAPD down"),
        ):
            # Should not raise
            engine._push_to_tapd("BUG-TEST")

    def test_notify_bug_created_handles_error(self):
        """_notify_bug_created should not raise on Feishu errors."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch(
            "src.integrations.feishu_client.FeishuNotifier",
            side_effect=RuntimeError("Feishu down"),
        ):
            # Should not raise
            engine._notify_bug_created({"bug_id": "BUG-1", "case_id": "TC-1"})

    def test_notify_bug_created_skipped_when_config_off(self):
        """When on_bug_created=False, _notify_bug_created returns early."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        with mock.patch(
            "src.engines.defect_loop.get_notification_config",
            return_value={"on_bug_created": False, "on_bug_resolved": False},
        ):
            with mock.patch("src.engines.defect_loop._feishu_notify_card") as mock_notify:
                engine._notify_bug_created({"bug_id": "BUG-SKIP", "case_id": "TC-1"})
                mock_notify.assert_not_called()

    def test_notify_acceptance_skipped_when_config_off(self):
        """When on_bug_resolved=False, _notify_acceptance_result returns early."""
        from unittest import mock
        engine = DefectLoopEngine(db_path=":memory:")
        mock_result = mock.MagicMock()
        mock_result.accepted = True
        with mock.patch(
            "src.engines.defect_loop.get_notification_config",
            return_value={"on_bug_created": False, "on_bug_resolved": False},
        ):
            with mock.patch("src.engines.defect_loop._feishu_notify_card") as mock_notify:
                engine._notify_acceptance_result("BUG-SKIP", mock_result)
                mock_notify.assert_not_called()
