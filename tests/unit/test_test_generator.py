import pytest
from scripts.unit_test_generator.code_analyzer import CodeAnalyzer, CodeAnalysis
from scripts.unit_test_generator.test_generator import TestGenerator

def test_generate_unit_test():
    analyzer = CodeAnalyzer()
    generator = TestGenerator()
    
    code = "def add(a, b): return a + b"
    analysis = analyzer.analyze(code)
    test_code = generator.generate(analysis, "test_add")
    
    assert "def test_add()" in test_code
    assert "result = add(1, 1)" in test_code
    assert "import pytest" in test_code
    assert "assert result is not None" in test_code

def test_generate_class_test():
    analyzer = CodeAnalyzer()
    generator = TestGenerator()
    
    code = """
class Calculator:
    def __init__(self, value=0):
        self.value = value
    
    def add(self, x):
        return self.value + x
"""
    analysis = analyzer.analyze(code)
    test_code = generator.generate(analysis, "test_calculator")
    
    assert "class TestCalculator" in test_code
    assert "def test_add(self)" in test_code
    assert "obj = Calculator(" in test_code
