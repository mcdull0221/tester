"""Knowledge base commands: kb-import + kb-search."""

import sys
from pathlib import Path

from src.utils.config import load_config
from src.utils.logger import setup_logger


def cmd_kb_import(args):
    """Import documents into the knowledge base."""
    config = load_config()
    setup_logger(level='INFO')

    from src.knowledge.ingestion_pipeline import IngestionPipeline
    from src.knowledge.embedding_provider import create_embedding_provider

    embedder = create_embedding_provider()
    pipeline = IngestionPipeline(embedder=embedder)

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 路径不存在: {args.input}")
        sys.exit(2)

    project = args.project or "default"
    print(f"正在导入知识库 (项目: {project})...")

    if input_path.is_file():
        results = [pipeline.ingest_file(input_path, project_name=project)]
    else:
        results = pipeline.ingest_directory(input_path, project_name=project, recursive=not args.no_recursive)

    success_count = sum(1 for r in results if r.get("status") == "ingested")
    skipped_count = sum(1 for r in results if r.get("status") == "already_imported")
    error_count = sum(1 for r in results if r.get("status") == "error")

    print(f"\n导入完成: {success_count} 新增, {skipped_count} 跳过, {error_count} 错误")
    stats = pipeline.get_stats()
    print(f"知识库状态: {stats.get('chunk_count', 0)} 片段, {stats.get('document_count', 0)} 文档")

    if error_count > 0:
        for r in results:
            if r.get("status") == "error":
                print(f"  [错误] {r.get('file', '?')}: {r.get('error', '?')}")

    pipeline.close()


def cmd_kb_search(args):
    """Search the knowledge base."""
    config = load_config()
    setup_logger(level='WARNING')

    from src.knowledge.knowledge_store import KnowledgeStore
    from src.knowledge.rag_engine import RAGEngine
    from src.knowledge.embedding_provider import create_embedding_provider

    embedder = create_embedding_provider()
    kb = KnowledgeStore(embedding_provider=embedder)
    engine = RAGEngine(kb, top_k=args.top_k or 5, similarity_threshold=0.0)

    results = engine.search(query=args.query, top_k=args.top_k or 5, module_name=args.module)

    if not results:
        print(f"未找到与 '{args.query}' 相关的文档片段")
        kb.close()
        return

    print(f"\n搜索: '{args.query}' — {len(results)} 条结果\n")
    for i, r in enumerate(results, 1):
        content_preview = r.content[:120].replace('\n', ' ')
        print(f"[{i}] 相似度={r.hybrid_score:.3f} | {r.doc_title or '?'}")
        print(f"    {content_preview}...")
        if getattr(args, 'verbose', False):
            print(f"    chunk_id={r.chunk_id}")
        print()

    kb.close()
