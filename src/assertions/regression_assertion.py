"""RegressionAssertion — screenshot comparison for visual regression."""
from __future__ import annotations
import os
from dataclasses import dataclass
from typing import Optional
from loguru import logger


@dataclass
class RegressionResult:
    """Result of regression assertion."""
    passed: bool
    deviation_score: float  # 0.0 = identical, 1.0 = completely different
    baseline_path: str = ""
    current_path: str = ""
    details: str = ""


class RegressionAssertion:
    """Screenshot-based visual regression testing."""

    # Default threshold for deviation
    DEFAULT_THRESHOLD = 0.15  # 15% deviation = fail

    def __init__(self, baseline_dir: str = "data/baselines",
                 threshold: float = DEFAULT_THRESHOLD):
        self._baseline_dir = baseline_dir
        self._threshold = threshold
        os.makedirs(baseline_dir, exist_ok=True)

    def get_baseline_path(self, case_id: str, step_no: int) -> str:
        """Get baseline image path for a case step."""
        return os.path.join(self._baseline_dir, f"{case_id}_step{step_no}.png")

    def has_baseline(self, case_id: str, step_no: int) -> bool:
        """Check if baseline exists."""
        path = self.get_baseline_path(case_id, step_no)
        return os.path.exists(path)

    def save_baseline(self, case_id: str, step_no: int,
                      screenshot_path: str) -> str:
        """Save current screenshot as baseline.

        Args:
            case_id: Test case ID
            step_no: Step number
            screenshot_path: Path to current screenshot

        Returns:
            Path to saved baseline
        """
        import shutil
        baseline_path = self.get_baseline_path(case_id, step_no)
        shutil.copy2(screenshot_path, baseline_path)
        logger.info(f"[Regression] Saved baseline: {baseline_path}")
        return baseline_path

    def compare(self, case_id: str, step_no: int,
                current_screenshot: str) -> RegressionResult:
        """Compare current screenshot with baseline.

        Args:
            case_id: Test case ID
            step_no: Step number
            current_screenshot: Path to current screenshot

        Returns:
            RegressionResult with deviation score
        """
        baseline_path = self.get_baseline_path(case_id, step_no)

        if not os.path.exists(baseline_path):
            # No baseline — save current as baseline and pass
            self.save_baseline(case_id, step_no, current_screenshot)
            return RegressionResult(
                passed=True,
                deviation_score=0.0,
                baseline_path=baseline_path,
                current_path=current_screenshot,
                details="No baseline found, saved current as baseline",
            )

        # Calculate structural similarity
        deviation = self._calculate_deviation(baseline_path, current_screenshot)
        passed = bool(deviation <= self._threshold)

        return RegressionResult(
            passed=passed,
            deviation_score=deviation,
            baseline_path=baseline_path,
            current_path=current_screenshot,
            details=f"Deviation: {deviation:.2%} (threshold: {self._threshold:.2%})",
        )

    def _calculate_deviation(self, path1: str, path2: str) -> float:
        """Calculate structural deviation between two images.

        This is a simplified implementation — production should use
        scikit-image's structural_similarity or similar.
        """
        try:
            from PIL import Image
            import numpy as np

            img1 = Image.open(path1).convert("L").resize((256, 256))
            img2 = Image.open(path2).convert("L").resize((256, 256))

            arr1 = np.array(img1, dtype=float)
            arr2 = np.array(img2, dtype=float)

            # Mean Absolute Error normalized to [0, 1]
            mae = np.mean(np.abs(arr1 - arr2)) / 255.0
            return mae

        except ImportError:
            logger.warning("[Regression] PIL/numpy not available, using file size comparison")
            size1 = os.path.getsize(path1)
            size2 = os.path.getsize(path2)
            return abs(size1 - size2) / max(size1, size2, 1)
