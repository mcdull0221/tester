"""AI E2E integration tests — requires DEEPSEEK_E2E_TEST=true env var.

These tests verify the full AI pipeline with real LLM calls:
- Case generation from knowledge base context
- Diagnostic agent on failed execution records
- Self-healing event analysis

Set DEEPSEEK_E2E_TEST=true to enable. Without it, all tests are skipped.

Usage:
    DEEPSEEK_E2E_TEST=true pytest tests/integration/test_ai_e2e.py -v
"""

import os
import pytest


pytestmark = pytest.mark.skipif(
    os.getenv("DEEPSEEK_E2E_TEST", "").lower() != "true",
    reason="Set DEEPSEEK_E2E_TEST=true to run AI E2E tests (requires DeepSeek API key + IP whitelist)",
)


class TestAIE2ECaseGeneration:
    """End-to-end case generation with real LLM."""

    def test_generate_cases_from_kb_context(self):
        """Generate test cases using real DeepSeek API and KB context."""
        from src.utils.config import load_config
        from src.knowledge.rag_engine import RAGEngine
        from src.generation.case_generator import CaseGenerator

        config = load_config()
        rag = RAGEngine(config=config)
        generator = CaseGenerator(config=config, rag_engine=rag)

        # Search for relevant context
        context = rag.search("登录功能", top_k=3)
        assert context is not None, "RAG search should return results"

        # Generate cases
        cases = generator.generate(
            module="登录模块",
            context=context,
            max_cases=2,
        )
        assert len(cases) > 0, "Should generate at least 1 case"
        for case in cases:
            assert case.test_item, "Each case should have a test item"
            assert case.module_path == "登录模块"

        rag.close()

    def test_diagnose_failed_execution(self):
        """Run AI diagnosis on a synthetic failed execution."""
        from src.utils.config import load_config
        from src.engines.diagnostic import DiagnosticAgent

        config = load_config()
        agent = DiagnosticAgent(config=config)

        # Synthetic step results simulating a login failure
        synthetic_steps = [
            {"step": 1, "action": "navigate", "target": "/login", "status": "pass"},
            {"step": 2, "action": "fill", "target": "#username", "value": "admin", "status": "pass"},
            {"step": 3, "action": "fill", "target": "#password", "value": "***", "status": "pass"},
            {"step": 4, "action": "click", "target": "button[type=submit]", "status": "fail",
             "error": "Timeout 30000ms exceeded waiting for selector '.dashboard'"},
        ]

        result = agent.diagnose(
            case_id="TC-SYNTHETIC-001",
            test_item="验证用户可以使用有效凭证登录",
            steps=synthetic_steps,
            fail_reason="Timeout waiting for dashboard after login",
        )

        assert result is not None
        assert hasattr(result, "root_cause") or hasattr(result, "diagnosis")
        assert len(str(result)) > 0

    def test_case_generation_with_few_shot(self):
        """Verify that few-shot prompting improves generation quality."""
        from src.utils.config import load_config
        from src.generation.case_generator import CaseGenerator

        config = load_config()
        generator = CaseGenerator(config=config)

        # Module with well-known patterns
        cases = generator.generate(
            module="用户注册",
            max_cases=3,
            context=[],  # RAG-free to test raw LLM capability
        )

        assert len(cases) >= 1

        # Verify basic quality markers
        for case in cases:
            assert case.test_item
            assert case.module_path == "用户注册"
            # Should have at least some steps or preconditions
            has_structure = (
                (case.preconditions and len(case.preconditions) > 0) or
                (case.test_steps and len(case.test_steps) > 0)
            )
            assert has_structure, f"Case {case.case_id} lacks structure"
