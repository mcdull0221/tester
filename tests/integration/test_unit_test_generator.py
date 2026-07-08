import pytest
import os
import tempfile
import sys

def test_end_to_end():
    """端到端测试：分析代码 → 生成测试 → 执行测试 → 生成报告"""
    from scripts.unit_test_generator.code_analyzer import CodeAnalyzer
    from scripts.unit_test_generator.test_generator import TestGenerator
    from scripts.unit_test_generator.test_runner import TestRunner
    from scripts.unit_test_generator.report_generator import ReportGenerator
    
    # 创建临时源码文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
        f.write("def multiply(a, b):\n    return a * b\n")
        source_file = f.name
    
    try:
        # 1. 分析
        analyzer = CodeAnalyzer()
        with open(source_file, 'r') as f:
            analysis = analyzer.analyze(f.read())
        assert len(analysis.functions) == 1
        
        # 2. 生成测试（包含源模块导入）
        generator = TestGenerator()
        # 获取源模块名
        source_module = os.path.basename(source_file).replace('.py', '')
        test_code = generator.generate(analysis, "test_multiply", source_module)
        assert "def test_multiply()" in test_code
        
        # 3. 写入测试文件
        test_file = source_file.replace('.py', '_test.py')
        with open(test_file, 'w') as f:
            f.write(test_code)
        
        # 4. 执行测试
        runner = TestRunner()
        result = runner.run(test_file)
        assert result.passed >= 1
        
        # 5. 生成报告
        report_gen = ReportGenerator()
        report = report_gen.generate(result, source_file)
        assert "通过:" in report
        
    finally:
        os.unlink(source_file)
        if os.path.exists(test_file):
            os.unlink(test_file)
