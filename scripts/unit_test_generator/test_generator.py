from .code_analyzer import CodeAnalysis

class TestGenerator:
    def generate(self, analysis: CodeAnalysis, test_name: str, source_module: str = None) -> str:
        lines = []
        
        # Imports
        lines.append("import pytest")
        if source_module:
            lines.append(f"from {source_module} import *")
        lines.append("")
        
        # Generate tests for functions
        for func in analysis.functions:
            if not func.is_method:
                test_code = self._generate_function_test(func)
                lines.append(test_code)
                lines.append("")
        
        # Generate tests for classes
        for cls in analysis.classes:
            test_code = self._generate_class_test(cls)
            lines.append(test_code)
            lines.append("")
        
        return "\n".join(lines)
    
    def _generate_function_test(self, func) -> str:
        params = ", ".join(["1"] * len(func.params))
        return f"""def test_{func.name}():
    result = {func.name}({params})
    assert result is not None"""
    
    def _generate_class_test(self, cls) -> str:
        lines = [f"class Test{cls.name}:"]
        
        # Generate init test
        init_method = next((m for m in cls.methods if m.name == "__init__"), None)
        if init_method:
            init_params = ", ".join(["0"] * len(init_method.params))
            lines.append(f"    def test_init(self):")
            lines.append(f"        obj = {cls.name}({init_params})")
            lines.append(f"        assert obj is not None")
            lines.append("")
        
        # Generate method tests
        for method in cls.methods:
            if method.name != "__init__":
                params = ", ".join(["0"] * len(method.params))
                lines.append(f"    def test_{method.name}(self):")
                lines.append(f"        obj = {cls.name}()")
                lines.append(f"        result = obj.{method.name}({params})")
                lines.append(f"        assert result is not None")
                lines.append("")
        
        return "\n".join(lines)
    
    def _generate_integration_test(self, analysis: CodeAnalysis) -> str:
        # Integration test generation logic
        pass
