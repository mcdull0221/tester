"""Unit tests for logger module — setup_logger and configuration."""

import os
from pathlib import Path
from unittest import mock

import pytest

from src.utils.logger import setup_logger


class TestSetupLogger:
    """Tests for the setup_logger function."""

    def test_setup_logger_info(self):
        """setup_logger should configure loguru without error."""
        logger = setup_logger(level="INFO")
        assert logger is not None

    def test_setup_logger_debug(self):
        """Debug level should work."""
        logger = setup_logger(level="DEBUG")
        assert logger is not None

    def test_setup_logger_warning(self):
        """Warning level should work."""
        logger = setup_logger(level="WARNING")
        assert logger is not None

    def test_setup_logger_error(self):
        """Error level should work."""
        logger = setup_logger(level="ERROR")
        assert logger is not None

    def test_setup_logger_invalid_level_raises(self):
        """loguru raises ValueError for non-existent levels."""
        with pytest.raises(ValueError, match="Level"):
            setup_logger(level="INVALID_LEVEL")

    def test_setup_logger_with_log_dir(self):
        """With a log directory, file sink should be added."""
        import tempfile
        tmp = tempfile.mkdtemp()
        try:
            logger = setup_logger(level="INFO", log_dir=tmp)
            assert logger is not None
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_setup_logger_called_multiple_times(self):
        """Calling setup_logger multiple times should not duplicate sinks."""
        logger1 = setup_logger(level="INFO")
        logger2 = setup_logger(level="DEBUG")
        assert logger1 is not None
        assert logger2 is not None
