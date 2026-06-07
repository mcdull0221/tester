"""MCP design platform commands: mcp-sync + mcp-status."""


def cmd_mcp_sync(args):
    """Sync data from design platforms (Figma/Calicat) to POKB and knowledge base."""
    from src.mcp_connectors.sync_pipeline import MCPSyncPipeline

    pipeline = MCPSyncPipeline()

    try:
        if args.all:
            print("正在同步所有 MCP 连接器...")
            results = pipeline.sync_all(args.project_id or "default")
            for result in results:
                _print_mcp_result(result)
        else:
            connector = args.connector or "figma"
            project_id = args.project_id or ("stub-login-flow" if connector == "figma" else "stub-ecommerce")
            print(f"正在同步: {connector} / {project_id}")
            result = pipeline.sync(
                connector, project_id,
                pokb_only=args.pokb_only,
                kb_only=args.kb_only,
            )
            _print_mcp_result(result)
    finally:
        pipeline.close()


def cmd_mcp_status(args):
    """Show MCP connector status."""
    from src.mcp_connectors.base_connector import MCPConnectorRegistry
    from src.utils.config import get_mcp_config

    config = get_mcp_config()
    registry = MCPConnectorRegistry()

    print(f"\n{'='*60}")
    print(f"  MCP 设计平台接入状态")
    print(f"{'='*60}")

    for name in registry.list_names():
        conn = registry.get(name)
        cfg = config.get(name, {})
        is_stub = "Stub" in type(conn).__name__

        print(f"\n  [{name.upper()}]")
        print(f"    类型: {'Stub (无 Token)' if is_stub else '真实连接'}")
        print(f"    服务器: {cfg.get('server_url', 'N/A')}")
        print(f"    已启用: {'是' if cfg.get('enabled') else '否'}")
        print(f"    超时: {cfg.get('timeout', 60)}s")

        if is_stub:
            try:
                projects = conn.list_projects()
                print(f"    Stub 项目: {len(projects)} 个")
                for proj in projects:
                    print(f"      - {proj.name} ({proj.project_id})")
            except Exception:
                pass
        else:
            try:
                conn.connect()
                print(f"    连接状态: 已连接 [OK]")
                conn.disconnect()
            except Exception as e:
                print(f"    连接状态: 未连接 ({e})")

    print(f"\n{'='*60}")
    print(f"  提示: 设置 FIGMA_ACCESS_TOKEN / CALICAT_ACCESS_TOKEN 以启用真实连接")
    print(f"{'='*60}\n")


def _print_mcp_result(result):
    """Print a single MCPResult in a readable format."""
    print(f"\n{'='*50}")
    print(f"  连接器: {result.connector_name}")
    print(f"  项目: {result.project_id}")
    print(f"{'='*50}")
    print(f"  设计文件: {result.total_designs}")
    print(f"  需求卡片: {result.total_requirements}")
    print(f"  POKB 绑定: {result.pokb_bindings_count}")
    print(f"  知识库片段: {result.knowledge_chunks_count}")
    if result.has_errors:
        print(f"  错误 ({len(result.errors)}):")
        for err in result.errors:
            print(f"    [X] {err}")
    else:
        print(f"  状态: 同步成功 [OK]")
    print()
