"""TestAgent — main orchestrator for AI testing capabilities.

Modes:
- explore: Autonomous page exploration and test point discovery
- execute: Execute test cases with smart mode selection
- assert: Visual assertion (basic/semantic/regression)
- learn: Update POKB and knowledge base from execution feedback
"""
from __future__ import annotations
from typing import Optional, TYPE_CHECKING
from loguru import logger

if TYPE_CHECKING:
    from src.storage.case_store import CaseStore
    from src.drivers.pokb import PageObjectKB
    from src.knowledge.rag_engine import RAGEngine
    from src.storage.execution_store import ExecutionStore
    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore
    from src.storage.case_model import TestCase, ExecutionResult


class TestAgent:
    """AI Test Agent — understand requirements, explore pages, execute operations, judge results.

    Usage:
        agent = TestAgent(case_store=..., pokb=..., ...)
        result = agent.execute_mode("explore", url="...", module_name="设备中心")
        result = agent.execute_mode("execute", case=test_case)
        result = agent.execute_mode("assert", page=page, expected="显示成功")
        result = agent.execute_mode("learn", execution_result=exec_result)
    """

    VALID_MODES = {"explore", "execute", "assert", "learn"}

    def __init__(
        self,
        case_store: "CaseStore",
        pokb: "PageObjectKB",
        rag_engine: "RAGEngine",
        execution_store: "ExecutionStore",
        exploration_store: "ExplorationStore",
        assertion_store: "AssertionStore",
        learning_store: "LearningStore",
    ):
        self._case_store = case_store
        self._pokb = pokb
        self._rag_engine = rag_engine
        self._execution_store = execution_store
        self._exploration_store = exploration_store
        self._assertion_store = assertion_store
        self._learning_store = learning_store

    def execute_mode(self, mode: str, **kwargs):
        """Route to the appropriate handler based on mode.

        Args:
            mode: One of "explore", "execute", "assert", "learn"
            **kwargs: Mode-specific arguments

        Returns:
            Mode-specific result object

        Raises:
            ValueError: If mode is not recognized
        """
        if mode not in self.VALID_MODES:
            raise ValueError(f"Unknown mode: {mode}. Valid modes: {self.VALID_MODES}")

        handler = getattr(self, f"_{mode}_handler")
        return handler(**kwargs)

    def _explore_handler(self, **kwargs):
        """Handle explore mode."""
        from src.agents.explorer_handler import ExplorerHandler
        handler = ExplorerHandler(
            agent=self,
            pokb=self._pokb,
            rag_engine=self._rag_engine,
            exploration_store=self._exploration_store,
        )
        return handler.explore(**kwargs)

    def _execute_handler(self, **kwargs):
        """Handle execute mode."""
        from src.agents.executor_handler import ExecutorHandler
        handler = ExecutorHandler(
            agent=self,
            case_store=self._case_store,
            pokb=self._pokb,
            execution_store=self._execution_store,
        )
        return handler.execute(**kwargs)

    def _assert_handler(self, **kwargs):
        """Handle assert mode."""
        from src.agents.assertion_handler import AssertionHandler
        handler = AssertionHandler(
            assertion_store=self._assertion_store,
        )
        return handler.assert_visual(**kwargs)

    def _learn_handler(self, **kwargs):
        """Handle learn mode."""
        from src.agents.learning_handler import LearningHandler
        handler = LearningHandler(
            pokb=self._pokb,
            rag_engine=self._rag_engine,
            learning_store=self._learning_store,
        )
        return handler.learn(**kwargs)
