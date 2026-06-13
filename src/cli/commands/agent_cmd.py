"""CLI commands for AI Test Agent."""
from __future__ import annotations
import json
from pathlib import Path
from loguru import logger


def cmd_agent_explore(args):
    """Execute agent explore command."""
    from src.agents.test_agent import TestAgent
    from src.storage.case_store import CaseStore
    from src.drivers.pokb import PageObjectKB
    from src.knowledge.rag_engine import RAGEngine
    from src.storage.execution_store import ExecutionStore
    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore

    db_path = str(Path(args.db) if hasattr(args, 'db') and args.db else "data/platform.db")

    agent = TestAgent(
        case_store=CaseStore(db_path=db_path),
        pokb=PageObjectKB(db_path="data/pokb.db"),
        rag_engine=RAGEngine(),
        execution_store=ExecutionStore(db_path=db_path),
        exploration_store=ExplorationStore(db_path=db_path),
        assertion_store=AssertionStore(db_path=db_path),
        learning_store=LearningStore(db_path=db_path),
    )

    result = agent.execute_mode(
        "explore",
        url=args.url,
        module_name=args.module,
        max_depth=args.depth,
        runner_mode=args.runner,
    )

    print(f"\n探索完成: {result['module_name']}")
    print(f"  发现页面: {result['pages_visited']}")
    print(f"  测试点: {len(result['test_points'])}")
    print(f"  建议用例: {len(result['suggested_cases'])}")
    print(f"  POKB更新: {len(result['pokb_updates'])}")
    print(f"\n报告已保存: ID={result['report_id']}")


def cmd_agent_execute(args):
    """Execute agent execute command."""
    from src.agents.test_agent import TestAgent
    from src.storage.case_store import CaseStore
    from src.drivers.pokb import PageObjectKB
    from src.knowledge.rag_engine import RAGEngine
    from src.storage.execution_store import ExecutionStore
    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore

    db_path = str(Path(args.db) if hasattr(args, 'db') and args.db else "data/platform.db")

    case_store = CaseStore(db_path=db_path)
    case = case_store.get(args.case_id)

    if not case:
        print(f"用例不存在: {args.case_id}")
        return

    agent = TestAgent(
        case_store=case_store,
        pokb=PageObjectKB(db_path="data/pokb.db"),
        rag_engine=RAGEngine(),
        execution_store=ExecutionStore(db_path=db_path),
        exploration_store=ExplorationStore(db_path=db_path),
        assertion_store=AssertionStore(db_path=db_path),
        learning_store=LearningStore(db_path=db_path),
    )

    result = agent.execute_mode(
        "execute",
        case=case,
        runner_mode=args.runner,
        headed=args.headed,
    )

    print(f"\n执行完成: {result['case_id']}")
    print(f"  执行模式: {result['runner_mode']}")
    print(f"  POKB覆盖率: {result['pokb_coverage']:.0%}")
    print(f"  结果: {result['result'].result}")


def cmd_agent_assert(args):
    """Execute agent assert command."""
    print(f"视觉断言: {args.expected}")
    print(f"  级别: {args.level}")
    print(f"  URL: {args.url}")


def cmd_agent_learn(args):
    """Execute agent learn command."""
    print(f"从执行记录学习: {args.exec_id}")


def register_agent_parser(subparsers):
    """Register agent command parsers."""
    p_agent = subparsers.add_parser('agent', help='AI Test Agent 命令')
    agent_sub = p_agent.add_subparsers(dest='agent_action', help='Agent 子命令')
    agent_sub.required = True

    # explore
    p_explore = agent_sub.add_parser('explore', help='自主探索页面')
    p_explore.add_argument('--url', '-u', required=True, help='目标 URL')
    p_explore.add_argument('--module', '-m', required=True, help='模块名称')
    p_explore.add_argument('--depth', '-d', type=int, default=3, help='探索深度')
    p_explore.add_argument('--runner', choices=['pokb', 'midscene', 'auto'],
                          default='auto', help='执行模式')
    p_explore.set_defaults(func=cmd_agent_explore)

    # execute
    p_execute = agent_sub.add_parser('execute', help='执行测试用例')
    p_execute.add_argument('--case-id', '-c', required=True, help='用例编号')
    p_execute.add_argument('--runner', choices=['pokb', 'midscene', 'auto', 'api'],
                          default='auto', help='执行模式')
    p_execute.add_argument('--headed', action='store_true', help='显示浏览器')
    p_execute.set_defaults(func=cmd_agent_execute)

    # assert
    p_assert = agent_sub.add_parser('assert', help='视觉断言')
    p_assert.add_argument('--url', '-u', required=True, help='页面 URL')
    p_assert.add_argument('--expected', '-e', required=True, help='预期结果')
    p_assert.add_argument('--level', choices=['basic', 'semantic', 'regression'],
                         default='semantic', help='断言级别')
    p_assert.set_defaults(func=cmd_agent_assert)

    # learn
    p_learn = agent_sub.add_parser('learn', help='从执行结果学习')
    p_learn.add_argument('--exec-id', '-e', required=True, help='执行记录 ID')
    p_learn.set_defaults(func=cmd_agent_learn)

    return p_agent
