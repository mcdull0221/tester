"""Platform status overview."""

import os

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.drivers.pokb import PageObjectKB
from src.storage.case_store import CaseStore
from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.cli.util import resolve_db_path


def cmd_status(args):
    """Show platform overview."""
    config = load_config()
    setup_logger(level='WARNING')
    db_path = resolve_db_path(args, config)

    case_store = CaseStore(db_path)
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)
    pokb = PageObjectKB()

    total_cases = case_store.count()
    enabled_cases = case_store.count(status='启用')
    pending_review = len(case_store.list_all(review_status='待评审', limit=9999))

    exec_stats = exec_store.get_statistics(days=7)
    pokb_health = pokb.get_health_summary()
    pokb_expired = len(pokb.get_expired(days=7))
    open_defects = defect_store.count_open()

    # KB Health
    kb_doc_count = _get_kb_doc_count()
    kb_chunk_count, kb_dimension = _get_kb_stats()

    # AI Status
    ai_provider, embedding_provider = _get_ai_status()

    # Test Plan Summary
    plan_total, plan_pending, plan_running = _get_plan_summary(db_path)

    print(f"""
  +=======================================+
  |     智能体自动化测试平台 -- 状态      |
  +---------------------------------------+
  |  测试用例                             |
  |    总计: {total_cases:5d}  启用: {enabled_cases:5d}  待评审: {pending_review:5d}    |
  +---------------------------------------+
  |  测试计划                             |
  |    总计: {plan_total:5d}  待执行: {plan_pending:5d}  执行中: {plan_running:5d}    |
  +---------------------------------------+
  |  POKB 页面对象库                      |
  |    条目: {pokb_health['active_entries']:5d}  过期(>7天): {pokb_expired:5d}        |
  |    累计自愈: {pokb_health['total_heals']:5d}  未验证: {pokb_health['never_validated']:5d}         |
  +---------------------------------------+
  |  执行统计 (近{exec_stats['days']}天)                  |
  |    总计: {exec_stats['total']:5d}  通过率: {exec_stats['pass_rate']:5.1f}%          |
  +---------------------------------------+
  |  缺陷                                 |
  |    未关闭: {open_defects:5d}                      |
  +---------------------------------------+
  |  知识库                               |
  |    文档: {kb_doc_count:5d}  片段: {kb_chunk_count:5d}  维度: {kb_dimension}      |
  +---------------------------------------+
  |  AI 状态                              |
  |    LLM: {ai_provider:<36} |
  |    嵌入: {embedding_provider:<34} |
  +=======================================+
""")

    case_store.close()
    exec_store.close()
    defect_store.close()
    pokb.close()


def _get_kb_doc_count() -> int:
    try:
        from src.knowledge.doc_index_store import DocIndexStore
        doc_store = DocIndexStore()
        count = doc_store.count()
        doc_store.close()
        return count
    except Exception:
        return 0


def _get_kb_stats() -> tuple:
    try:
        from src.knowledge.knowledge_store import KnowledgeStore
        kb = KnowledgeStore()
        stats = kb.get_collection_stats()
        kb.close()
        return stats.get("chunk_count", 0), str(stats.get("dimension", "N/A"))
    except Exception:
        return 0, "N/A"


def _get_ai_status() -> tuple:
    ai_provider = "stub (no API key)"
    embedding_provider = "stub"
    if os.getenv("ANTHROPIC_API_KEY"):
        ai_provider = "Anthropic [OK]"
    elif os.getenv("OPENAI_API_KEY"):
        ai_provider = "OpenAI [OK]"
    if os.getenv("OPENAI_API_KEY"):
        embedding_provider = "openai [OK]"
    else:
        try:
            import sentence_transformers  # noqa: F401
            embedding_provider = "local (BGE-M3) [OK]"
        except ImportError:
            embedding_provider = "stub (no embedding service)"
    return ai_provider, embedding_provider


def _get_plan_summary(db_path: str) -> tuple:
    try:
        from src.storage.plan_store import PlanStore
        ps = PlanStore(db_path)
        summary = ps.get_summary()
        ps.close_connection()
        return summary["total_plans"], summary["pending"], summary["running"]
    except Exception:
        return 0, 0, 0
