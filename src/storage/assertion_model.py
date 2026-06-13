"""Assertion result and baseline data models."""
from dataclasses import dataclass


@dataclass
class AssertionResult:
    """Visual assertion result."""
    id: int = 0
    exec_id: str = ""
    case_id: str = ""
    step_no: int = 0
    assertion_text: str = ""
    passed: bool = False
    level: str = "basic"       # basic | semantic | regression
    confidence: float = 0.0
    screenshot_path: str = ""
    baseline_path: str = ""
    deviation_score: float = 0.0
    vl_reasoning: str = ""
    created_at: str = ""


@dataclass
class AssertionBaseline:
    """Assertion baseline for regression testing."""
    id: int = 0
    case_id: str = ""
    step_no: int = 0
    assertion_text: str = ""
    baseline_image: str = ""
    assertion_level: str = "regression"
    created_at: str = ""
    updated_at: str = ""
