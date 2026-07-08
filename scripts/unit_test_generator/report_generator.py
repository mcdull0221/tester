from scripts.unit_test_generator.test_runner import TestResult

class ReportGenerator:
    def generate(self, result: TestResult, source_file: str) -> str:
        lines = []
        lines.append("=" * 50)
        lines.append("单元测试报告")
        lines.append("=" * 50)
        lines.append(f"源码文件: {source_file}")
        lines.append("")
        lines.append(f"通过: {result.passed}")
        lines.append(f"失败: {result.failed}")
        
        if result.errors:
            lines.append("")
            lines.append("错误:")
            for error in result.errors:
                lines.append(f"  - {error[:100]}")
        
        lines.append("=" * 50)
        
        return "\n".join(lines)
