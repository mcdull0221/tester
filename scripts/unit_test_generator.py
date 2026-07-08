#!/usr/bin/env python3
"""Unit Test Generator - 自动生成单元测试并执行"""
import sys
import os

# 添加脚本目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from unit_test_generator.code_analyzer import CodeAnalyzer
from unit_test_generator.test_generator import TestGenerator
from unit_test_generator.test_runner import TestRunner
from unit_test_generator.report_generator import ReportGenerator

def main():
    if len(sys.argv) < 2:
        print("用法: python unit_test_generator.py <源码文件路径>")
        sys.exit(1)
    
    source_file = sys.argv[1]
    
    if not os.path.exists(source_file):
        print(f"错误: 文件不存在 - {source_file}")
        sys.exit(1)
    
    # 读取源码
    with open(source_file, "r", encoding="utf-8") as f:
        source_code = f.read()
    
    print(f"[1/4] 分析源码: {source_file}")
    analyzer = CodeAnalyzer()
    analysis = analyzer.analyze(source_code)
    print(f"  发现 {len(analysis.functions)} 个函数, {len(analysis.classes)} 个类")
    print(f"  测试类型: {analysis.test_type}")
    
    # 生成测试文件
    test_filename = f"test_{os.path.basename(source_file).replace('.py', '')}.py"
    test_path = os.path.join("tests", "unit", test_filename)
    
    print(f"\n[2/4] 生成测试文件: {test_path}")
    generator = TestGenerator()
    test_code = generator.generate(analysis, test_filename.replace('.py', ''))
    
    os.makedirs(os.path.dirname(test_path), exist_ok=True)
    with open(test_path, "w", encoding="utf-8") as f:
        f.write(test_code)
    print(f"  已生成 {test_code.count('def test_')} 个测试用例")
    
    # 执行测试
    print(f"\n[3/4] 执行测试...")
    runner = TestRunner()
    result = runner.run(test_path)
    
    # 生成报告
    print(f"\n[4/4] 生成报告")
    report_gen = ReportGenerator()
    report = report_gen.generate(result, source_file)
    print(report)

if __name__ == "__main__":
    main()
