import pytest
from scripts.unit_test_generator.code_analyzer import CodeAnalyzer, CodeAnalysis

def test_analyze_simple_function():
    analyzer = CodeAnalyzer()
    analysis = analyzer.analyze("def add(a, b): return a + b")
    assert len(analysis.functions) == 1
    assert analysis.functions[0].name == "add"
    assert analysis.functions[0].params == ["a", "b"]

def test_analyze_class():
    analyzer = CodeAnalyzer()
    code = """
class Calculator:
    def __init__(self, value=0):
        self.value = value
    
    def add(self, x):
        return self.value + x
"""
    analysis = analyzer.analyze(code)
    assert len(analysis.classes) == 1
    assert analysis.classes[0].name == "Calculator"
    assert len(analysis.classes[0].methods) == 2

def test_detect_test_type():
    analyzer = CodeAnalyzer()
    # 纯函数 → 单元测试
    analysis = analyzer.analyze("def add(a, b): return a + b")
    assert analysis.test_type == "unit"
    
    # 有数据库操作 → 集成测试
    code = """
import db

def save_data(data):
    db = connect_db()
    db.insert(data)
"""
    analysis = analyzer.analyze(code)
    assert analysis.test_type == "integration"
