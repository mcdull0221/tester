import pytest
from scripts.unit_test_generator.test_runner import TestRunner, TestResult

def test_run_tests():
    runner = TestRunner()
    # 创建一个简单的测试文件
    test_file = "tests/unit/test_example.py"
    with open(test_file, "w") as f:
        f.write("def test_example():\n    assert 1 + 1 == 2\n")
    
    result = runner.run(test_file)
    assert result.passed >= 1
    assert result.failed == 0
    
    # 清理
    import os
    os.remove(test_file)
