import ast
from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class FunctionInfo:
    name: str
    params: List[str]
    is_method: bool = False
    is_async: bool = False
    has_return: bool = True
    dependencies: List[str] = field(default_factory=list)

@dataclass
class ClassInfo:
    name: str
    methods: List[FunctionInfo]
    base_classes: List[str]

@dataclass
class CodeAnalysis:
    functions: List[FunctionInfo]
    classes: List[ClassInfo]
    test_type: str  # "unit" or "integration"
    imports: List[str]

class CodeAnalyzer:
    def analyze(self, source_code: str) -> CodeAnalysis:
        tree = ast.parse(source_code)
        
        functions = []
        classes = []
        imports = []
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                params = [arg.arg for arg in node.args.args]
                deps = self._extract_dependencies(node)
                functions.append(FunctionInfo(
                    name=node.name,
                    params=params,
                    dependencies=deps
                ))
            elif isinstance(node, ast.ClassDef):
                methods = []
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        params = [arg.arg for arg in item.args.args]
                        methods.append(FunctionInfo(
                            name=item.name,
                            params=params,
                            is_method=True
                        ))
                classes.append(ClassInfo(
                    name=node.name,
                    methods=methods,
                    base_classes=[base.id for base in node.bases if isinstance(base, ast.Name)]
                ))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)
        
        test_type = self._detect_test_type(imports, functions)
        
        return CodeAnalysis(
            functions=functions,
            classes=classes,
            test_type=test_type,
            imports=imports
        )
    
    def _extract_dependencies(self, node: ast.FunctionDef) -> List[str]:
        deps = []
        for child in ast.walk(node):
            if isinstance(child, ast.Name):
                deps.append(child.id)
        return list(set(deps))
    
    def _detect_test_type(self, imports: List[str], functions: List[FunctionInfo]) -> str:
        integration_keywords = ["db", "database", "sql", "http", "request", "api"]
        for imp in imports:
            if any(kw in imp.lower() for kw in integration_keywords):
                return "integration"
        return "unit"
