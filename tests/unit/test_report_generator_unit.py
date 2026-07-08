import pytest
from scripts.unit_test_generator.test_runner import TestResult
from scripts.unit_test_generator.report_generator import ReportGenerator

def test_generate_report():
    generator = ReportGenerator()
    result = TestResult(passed=5, failed=1, errors=["test_error"], output="test output")
    report = generator.generate(result, "src/example.py")
    
    assert "通过: 5" in report
    assert "失败: 1" in report
    assert "src/example.py" in report
