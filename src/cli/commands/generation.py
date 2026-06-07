"""AI generation and review commands."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.drivers.pokb import PageObjectKB
from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase
from src.cli.util import resolve_db_path


def cmd_generate(args):
    """Generate test cases from knowledge base context."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    from src.agents.case_generator import CaseGenerationAgent
    from src.knowledge.knowledge_store import KnowledgeStore
    from src.knowledge.rag_engine import RAGEngine
    from src.knowledge.embedding_provider import create_embedding_provider

    case_store = CaseStore(db_path)
    pokb = PageObjectKB()

    embedder = create_embedding_provider()
    kb = KnowledgeStore(embedding_provider=embedder)
    rag_engine = RAGEngine(kb, top_k=args.context_k or 8, similarity_threshold=0.0)

    agent = CaseGenerationAgent(case_store=case_store, rag_engine=rag_engine, pokb=pokb)

    module_name = args.module or "通用模块"
    max_cases = args.max_cases or 5

    print(f"\n正在为 '{module_name}' 生成测试用例 (最多 {max_cases} 条)...")
    if getattr(args, 'no_ai', False):
        print("提示: --no-ai 模式 — 仅使用 Stub 示例用例\n")
    else:
        print("提示: 配置 API Key 后自动使用真实 AI；当前使用 Stub 示例\n")

    result = agent.generate(module_name=module_name, max_cases=max_cases)

    if result.status == "error":
        print(f"生成失败: {result.error}")
    else:
        print(f"生成完成: {len(result.case_ids)} 条用例, {len(result.pokb_ids)} 个选择器绑定")
        for case_id in result.case_ids:
            case = case_store.get(case_id)
            if case:
                print(f"  {case_id}: [{case.priority}] {case.test_item}")

    if result.error and result.status != "error":
        print(f"警告: {result.error}")

    case_store.close()
    pokb.close()
    kb.close()


def cmd_review_requirement(args):
    """Review a requirement document before test design."""
    config = load_config()
    setup_logger(level='INFO')

    module_name = args.module or "通用模块"

    from src.agents.requirement_reviewer import RequirementReviewAgent
    from src.knowledge.knowledge_store import KnowledgeStore
    from src.knowledge.rag_engine import RAGEngine
    from src.knowledge.embedding_provider import create_embedding_provider

    embedder = create_embedding_provider()
    kb = KnowledgeStore(embedding_provider=embedder)

    if args.text:
        rag_engine = None
        requirement_text = args.text
    elif args.file:
        rag_engine = None
        with open(args.file, 'r', encoding='utf-8') as f:
            requirement_text = f.read()
        print(f"已读取文件: {args.file}")
    else:
        rag_engine = RAGEngine(kb, top_k=8, similarity_threshold=0.0)
        requirement_text = None

    agent = RequirementReviewAgent(rag_engine=rag_engine)

    print(f"\n正在评审 '{module_name}' 需求文档...")
    result = agent.review(module_name=module_name, requirement_text=requirement_text)

    print()
    print(result.format_markdown())

    if result.error:
        print(f"\n[错误] {result.error}")

    kb.close()


def cmd_review(args):
    """Review a generated test case — set review status."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    store = CaseStore(db_path)

    if not args.case_id:
        pending = store.list_all(review_status='待评审', limit=args.limit or 20)
        if not pending:
            print("无待评审用例")
            store.close()
            return
        print(f"\n待评审用例 ({len(pending)} 条):\n")
        for c in pending:
            print(f"  {c.case_id}: [{c.priority}] {c.test_item}")
        store.close()
        return

    case = store.get(args.case_id)
    if not case:
        print(f"错误: 用例 {args.case_id} 不存在")
        store.close()
        sys.exit(2)

    valid_statuses = ['评审通过', '需修改', '评审不通过']
    new_status = args.status
    if new_status not in valid_statuses:
        print(f"错误: 评审状态必须是 {valid_statuses} 之一")
        store.close()
        sys.exit(2)

    updated = TestCase(
        case_id=case.case_id,
        sub_function=case.sub_function,
        test_item=case.test_item,
        priority=case.priority,
        preconditions=case.preconditions,
        test_steps=case.test_steps,
        expected_result=case.expected_result,
        review_status=new_status,
        reviewed_by=args.reviewer or 'cli',
        review_comment=args.comment or '',
    )
    store.update(updated)
    print(f"\n{case.case_id} 评审状态: {case.review_status} → {new_status}")

    store.close()
