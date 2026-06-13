"""Tests for RegressionAssertion — screenshot comparison."""
import pytest
import tempfile
import os
from src.assertions.regression_assertion import RegressionAssertion


@pytest.fixture
def tmp_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def assertion(tmp_dir):
    baseline_dir = os.path.join(tmp_dir, "baselines")
    return RegressionAssertion(baseline_dir=baseline_dir)


class TestRegressionAssertion:
    """Test regression assertion logic."""

    def test_no_baseline_saves_and_passes(self, assertion, tmp_dir):
        """When no baseline exists, save current and pass."""
        screenshot = os.path.join(tmp_dir, "current.png")
        with open(screenshot, "wb") as f:
            f.write(b"fake png data")

        result = assertion.compare("TC-001", step_no=1, current_screenshot=screenshot)
        assert result.passed is True
        assert result.deviation_score == 0.0
        assert assertion.has_baseline("TC-001", step_no=1)

    def test_identical_images_pass(self, assertion, tmp_dir):
        """Identical images should pass."""
        try:
            from PIL import Image

            baseline = os.path.join(tmp_dir, "baseline.png")
            img = Image.new("L", (256, 256), 128)
            img.save(baseline)

            current = os.path.join(tmp_dir, "current.png")
            img.save(current)

            assertion.save_baseline("TC-002", step_no=1, screenshot_path=baseline)

            result = assertion.compare("TC-002", step_no=1, current_screenshot=current)
            assert result.passed is True
            assert result.deviation_score == 0.0

        except ImportError:
            pytest.skip("PIL not available")

    def test_different_images_fail(self, assertion, tmp_dir):
        """Different images should fail when deviation > threshold."""
        try:
            from PIL import Image

            baseline = os.path.join(tmp_dir, "baseline.png")
            img1 = Image.new("L", (256, 256), 255)
            img1.save(baseline)

            current = os.path.join(tmp_dir, "current.png")
            img2 = Image.new("L", (256, 256), 0)
            img2.save(current)

            assertion.save_baseline("TC-003", step_no=1, screenshot_path=baseline)

            result = assertion.compare("TC-003", step_no=1, current_screenshot=current)
            assert result.passed is False
            assert result.deviation_score > 0.5

        except ImportError:
            pytest.skip("PIL not available")
