#!/usr/bin/env python
"""智能体自动化测试平台 — CLI Entry Point

Usage:
  python run.py execute --case-id TC-xxx    Execute single test case
  python run.py execute --module 登录模块    Execute all cases in a module
  python run.py list                         List all test cases
  python run.py status                       Platform overview
  python run.py import --type excel --input file.xlsx
  python run.py export --output cases.xlsx
  python run.py kb-import --input docs/      Import docs to knowledge base
  python run.py kb-search --query "登录"      Search knowledge base
  python run.py generate --module 登录模块    Generate test cases via AI
  python run.py review-requirement --module 登录模块  Review requirement quality
  python run.py review --case-id TC-xxx      Review a generated test case
  python run.py test-plan create --name "冒烟" --cases TC-xxx
  python run.py test-plan list
  python run.py test-plan run --plan-id PLAN-xxx --workers 2
  python run.py batch-execute --module 登录模块 --workers 3
  python run.py tapd-sync --push --bug-id BUG-xxx
  python run.py feishu-test
  python run.py diagnose --exec-id EXEC-xxx
  python run.py accept --bug-id BUG-xxx
  python run.py mcp-sync --connector figma
  python run.py mcp-status
  python run.py schedule set --plan-id PLAN-xxx --cron "0 9 * * 1-5"
  python run.py schedule list
  python run.py schedule start
  python run.py report --plan-id PLAN-xxx --format html
  python run.py report --defects --days 7
  python run.py analytics --days 30
  python run.py dashboard
  python run.py pokb crawl --url http://localhost:8501/#/cases --name "用例管理"
  python run.py pokb crawl-flow --start-url http://localhost:8501/ --steps "点击用例管理,点击新建用例"
  python run.py pokb refresh --days 7
"""
import sys
import argparse
import textwrap
from pathlib import Path

# Load environment variables BEFORE any project imports
from dotenv import load_dotenv
load_dotenv(override=True)

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.cli.commands import (  # noqa: E402
    cmd_execute, cmd_list, cmd_status,
    cmd_import, cmd_export,
    cmd_kb_import, cmd_kb_search,
    cmd_generate, cmd_review, cmd_review_requirement,
    cmd_test_plan_create, cmd_test_plan_list, cmd_test_plan_run,
    cmd_batch_execute,
    cmd_tapd_sync, cmd_feishu_test, cmd_feishu_listen,
    cmd_diagnose, cmd_accept,
    cmd_mcp_sync, cmd_mcp_status,
    cmd_schedule, cmd_report, cmd_analytics,
    cmd_pokb_crawl, cmd_pokb_crawl_flow, cmd_pokb_refresh,
)
from src.cli.args import (  # noqa: E402
    add_db_arg, add_headless_arg, add_workers_arg,
    add_module_arg, add_priority_arg, add_limit_arg, add_embedding_arg,
    add_browser_arg,
)


def main():
    # ── Startup: validate configuration ─────────────────
    from src.utils.config import validate_config
    warnings_list = validate_config()
    errors = [w for w in warnings_list if w.level == "error"]
    if errors:
        print("[CONFIG ERROR] 配置验证发现严重错误，无法启动:")
        for e in errors:
            print(f"  [{e.category}] {e.message}")
        sys.exit(1)
    non_error = [w for w in warnings_list if w.level != "error"]
    if non_error:
        for w in non_error:
            print(f"[CONFIG WARNING] [{w.category}] {w.message}")

    parser = argparse.ArgumentParser(
        description="智能体自动化测试平台 CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
        示例:
          python run.py execute --case-id TC-20260521-0001
          python run.py execute --module 登录模块 --priority P0
          python run.py list --module 登录 --priority P0
          python run.py list --review 待评审
          python run.py status
          python run.py import --type excel --input cases.xlsx --module 登录模块
          python run.py import --type xmind --input scenarios.xmind
          python run.py export --output data/cases/导出.xlsx
          python run.py kb-import --input docs/ --project demo
          python run.py kb-search --query "登录流程"
          python run.py generate --module 登录模块 --max-cases 5
          python run.py review-requirement --module 登录模块
          python run.py review-requirement --module 登录模块 --text "需求: 用户登录功能"
          python run.py review-requirement --module 登录模块 --file path/to/prd.md
          python run.py review --case-id TC-xxx --status 评审通过
          python run.py test-plan create --name "冒烟测试" --cases TC-xxx,TC-yyy
          python run.py test-plan list
          python run.py test-plan run --plan-id PLAN-xxx --workers 2
          python run.py batch-execute --module 登录模块 --workers 3
          python run.py tapd-sync --push --bug-id BUG-xxx
          python run.py tapd-sync --pull
          python run.py feishu-test
          python run.py diagnose --exec-id EXEC-xxx
          python run.py accept --bug-id BUG-xxx
          python run.py mcp-sync --connector figma --project-id stub-login-flow
          python run.py mcp-sync --all
          python run.py mcp-status
        """),
    )

    sub = parser.add_subparsers(dest='command', help='可用命令')
    sub.required = True

    # --- execute ---
    p_exec = sub.add_parser('execute', help='执行测试用例')
    p_exec.add_argument('--case-id', help='用例编号 (单个执行)')
    add_module_arg(p_exec)
    add_priority_arg(p_exec)
    add_headless_arg(p_exec)
    add_browser_arg(p_exec)
    p_exec.add_argument('--viewport', help='视口尺寸 (宽x高)')
    p_exec.add_argument('--runner', choices=['pokb', 'midscene', 'auto', 'api'], default='pokb',
                        help='执行模式: pokb(默认,零LLM) | midscene(AI视觉) | auto(智能回退) | api(纯接口)')
    add_db_arg(p_exec)
    p_exec.set_defaults(func=cmd_execute)

    # --- list ---
    p_list = sub.add_parser('list', help='列出测试用例')
    add_module_arg(p_list)
    add_priority_arg(p_list)
    p_list.add_argument('--status', '-s', help='状态过滤 (启用/禁用/废弃)')
    p_list.add_argument('--review', help='评审状态过滤')
    add_limit_arg(p_list)
    add_db_arg(p_list)
    p_list.set_defaults(func=cmd_list)

    # --- status ---
    p_stat = sub.add_parser('status', help='平台状态概览')
    add_db_arg(p_stat)
    p_stat.set_defaults(func=cmd_status)

    # --- import ---
    p_imp = sub.add_parser('import', help='导入测试用例')
    p_imp.add_argument('--type', '-t', required=True, choices=['excel', 'xmind'], help='导入类型')
    p_imp.add_argument('--input', '-i', required=True, help='输入文件路径')
    add_module_arg(p_imp)
    p_imp.add_argument('--sheet', help='Excel Sheet 名称 (仅 excel)')
    p_imp.add_argument('--mapping', help='列映射 JSON (仅 excel)')
    p_imp.add_argument('--structure', help='层级映射 (仅 xmind)')
    add_db_arg(p_imp)
    p_imp.set_defaults(func=cmd_import)

    # --- export ---
    p_exp = sub.add_parser('export', help='导出用例到 Excel')
    p_exp.add_argument('--output', '-o', help='输出文件路径')
    add_db_arg(p_exp)
    p_exp.set_defaults(func=cmd_export)

    # --- kb-import ---
    p_kbi = sub.add_parser('kb-import', help='导入文档到知识库')
    p_kbi.add_argument('--input', '-i', required=True, help='输入文件或目录路径')
    p_kbi.add_argument('--project', '-p', help='项目名称')
    p_kbi.add_argument('--no-recursive', action='store_true', help='不递归导入子目录')
    add_embedding_arg(p_kbi)
    p_kbi.set_defaults(func=cmd_kb_import)

    # --- kb-search ---
    p_kbs = sub.add_parser('kb-search', help='搜索知识库')
    p_kbs.add_argument('--query', '-q', required=True, help='搜索查询')
    add_module_arg(p_kbs)
    p_kbs.add_argument('--top-k', '-n', type=int, help='返回结果数 (默认 5)')
    p_kbs.add_argument('--verbose', '-v', action='store_true', help='详细输出')
    add_embedding_arg(p_kbs)
    p_kbs.set_defaults(func=cmd_kb_search)

    # --- generate ---
    p_gen = sub.add_parser('generate', help='AI 生成测试用例')
    add_module_arg(p_gen)
    p_gen.add_argument('--max-cases', '-n', type=int, help='最大生成用例数 (默认 5)')
    p_gen.add_argument('--context-k', type=int, help='RAG 检索片段数 (默认 8)')
    p_gen.add_argument('--no-ai', action='store_true', help='强制使用 Stub 模式 (不调用真实 AI)')
    add_embedding_arg(p_gen)
    add_db_arg(p_gen)
    p_gen.set_defaults(func=cmd_generate)

    # --- review (case review) ---
    p_rev = sub.add_parser('review', help='评审测试用例')
    p_rev.add_argument('--case-id', help='用例编号 (不指定则列出待评审用例)')
    p_rev.add_argument('--status', '-s', help='评审结果: 评审通过/需修改/评审不通过')
    p_rev.add_argument('--reviewer', help='评审人')
    p_rev.add_argument('--comment', help='评审意见')
    add_limit_arg(p_rev)
    add_db_arg(p_rev)
    p_rev.set_defaults(func=cmd_review)

    # --- review-requirement ---
    p_rreq = sub.add_parser('review-requirement', help='AI 需求评审 (从测试+用户视角评审需求质量)')
    add_module_arg(p_rreq)
    p_rreq.add_argument('--text', help='直接输入需求文本 (跳过知识库检索)')
    p_rreq.add_argument('--file', '-f', help='从文件读取需求文本')
    add_embedding_arg(p_rreq)
    p_rreq.set_defaults(func=cmd_review_requirement)

    # --- test-plan (nested) ---
    p_tp = sub.add_parser('test-plan', help='测试计划管理')
    tp_sub = p_tp.add_subparsers(dest='tp_command', help='测试计划子命令')
    tp_sub.required = True

    p_tpc = tp_sub.add_parser('create', help='创建测试计划')
    p_tpc.add_argument('--name', '-n', required=True, help='计划名称')
    p_tpc.add_argument('--plan-type', '-t', choices=['冒烟测试', '回归测试', '全量测试', '自定义'],
                       help='计划类型 (默认: 自定义)')
    p_tpc.add_argument('--cases', '-c', help='用例编号列表，逗号分隔')
    add_module_arg(p_tpc)
    p_tpc.add_argument('--trigger', choices=['手动', '定时', 'CI触发'], help='触发方式 (默认: 手动)')
    p_tpc.add_argument('--created-by', help='创建人')
    add_db_arg(p_tpc)
    p_tpc.set_defaults(func=cmd_test_plan_create)

    p_tpl = tp_sub.add_parser('list', help='列出测试计划')
    p_tpl.add_argument('--status', '-s', choices=['待执行', '执行中', '已完成', '已关闭'], help='按状态过滤')
    p_tpl.add_argument('--plan-type', '-t', choices=['冒烟测试', '回归测试', '全量测试', '自定义'], help='按类型过滤')
    add_limit_arg(p_tpl)
    add_db_arg(p_tpl)
    p_tpl.set_defaults(func=cmd_test_plan_list)

    p_tpr = tp_sub.add_parser('run', help='执行测试计划中所有用例')
    p_tpr.add_argument('--plan-id', '-p', required=True, help='计划编号')
    add_workers_arg(p_tpr)
    p_tpr.add_argument('--sequential', '-s', action='store_true', help='串行模式 (调试用)')
    add_headless_arg(p_tpr, default=False)
    add_browser_arg(p_tpr)
    add_db_arg(p_tpr)
    p_tpr.set_defaults(func=cmd_test_plan_run)

    # --- mcp-sync ---
    p_msync = sub.add_parser('mcp-sync', help='从设计平台同步数据到 POKB/知识库')
    p_msync.add_argument('--connector', '-c', choices=['figma', 'calicat'], help='MCP 连接器 (默认: figma)')
    p_msync.add_argument('--project-id', '-p', help='项目/文件 ID')
    p_msync.add_argument('--all', '-a', action='store_true', help='同步所有已注册的连接器')
    p_msync.add_argument('--pokb-only', action='store_true', help='仅同步设计→POKB，跳过需求→KB')
    p_msync.add_argument('--kb-only', action='store_true', help='仅同步需求→KB，跳过设计→POKB')
    p_msync.set_defaults(func=cmd_mcp_sync)

    # --- mcp-status ---
    p_mstat = sub.add_parser('mcp-status', help='查看 MCP 连接器状态')
    p_mstat.set_defaults(func=cmd_mcp_status)

    # --- batch-execute ---
    p_batch = sub.add_parser('batch-execute', help='批量执行用例（按条件筛选）')
    add_module_arg(p_batch)
    add_priority_arg(p_batch)
    add_limit_arg(p_batch)
    add_workers_arg(p_batch)
    add_headless_arg(p_batch, default=False)
    add_browser_arg(p_batch)
    p_batch.add_argument('--runner', choices=['pokb', 'midscene', 'auto', 'api'], default='pokb',
                         help='执行模式: pokb(默认,零LLM) | midscene(AI视觉) | auto(智能回退) | api(纯接口)')
    add_db_arg(p_batch)
    p_batch.set_defaults(func=cmd_batch_execute)

    # --- tapd-sync ---
    p_tapd = sub.add_parser('tapd-sync', help='同步缺陷到 TAPD')
    p_tapd.add_argument('--bug-id', help='推送指定缺陷到 TAPD')
    p_tapd.add_argument('--all', action='store_true', help='推送所有未同步的缺陷')
    p_tapd.add_argument('--pull', action='store_true', help='从 TAPD 拉取缺陷更新')
    p_tapd.add_argument('--status', help='拉取时按状态过滤')
    add_db_arg(p_tapd)
    p_tapd.set_defaults(func=cmd_tapd_sync)

    # --- feishu-listen ---
    p_flisten = sub.add_parser('feishu-listen', help='启动飞书 WebSocket 事件监听守护进程')
    add_db_arg(p_flisten)
    p_flisten.add_argument('--interval', type=int, default=60,
                           help='Bitable 定期同步间隔秒数 (默认 60)')
    p_flisten.set_defaults(func=cmd_feishu_listen)

    # --- diagnose ---
    p_diag = sub.add_parser('diagnose', help='对失败执行记录运行 AI 诊断')
    p_diag.add_argument('--exec-id', '-e', required=True, help='执行记录编号')
    p_diag.add_argument('--verbose', '-v', action='store_true', help='显示原始 LLM 输出')
    p_diag.set_defaults(func=cmd_diagnose)

    # --- accept ---
    p_acc = sub.add_parser('accept', help='验收缺陷修复（重跑关联用例）')
    p_acc.add_argument('--bug-id', '-b', help='缺陷编号')
    p_acc.add_argument('--plan-id', '-p', help='按计划验收所有已修复缺陷')
    add_headless_arg(p_acc, default=False)
    add_db_arg(p_acc)
    p_acc.set_defaults(func=cmd_accept)

    # --- dashboard ---
    p_dash = sub.add_parser('dashboard', help='启动 Web 管理台 (Streamlit)')
    p_dash.add_argument('--port', type=int, default=8501, help='监听端口 (默认 8501)')
    p_dash.set_defaults(func=_cmd_dashboard)

    # --- schedule (nested) ---
    p_sched = sub.add_parser('schedule', help='定时执行管理')
    sched_sub = p_sched.add_subparsers(dest='schedule_action', help='调度子命令')
    sched_sub.required = True

    p_sset = sched_sub.add_parser('set', help='为测试计划设置定时执行')
    p_sset.add_argument('--plan-id', '-p', required=True, help='计划编号')
    p_sset.add_argument('--cron', '-c', required=True, help='Cron 表达式 (例: "0 9 * * 1-5")')
    add_db_arg(p_sset)
    p_sset.set_defaults(func=cmd_schedule)

    p_srm = sched_sub.add_parser('remove', help='移除测试计划的定时执行')
    p_srm.add_argument('--plan-id', '-p', required=True, help='计划编号')
    add_db_arg(p_srm)
    p_srm.set_defaults(func=cmd_schedule)

    p_slist = sched_sub.add_parser('list', help='列出所有定时执行计划')
    add_db_arg(p_slist)
    p_slist.set_defaults(func=cmd_schedule)

    p_sstart = sched_sub.add_parser('start', help='启动调度器后台守护进程')
    p_sstart.add_argument('--interval', type=int, default=60, help='轮询间隔秒数 (默认 60)')
    add_workers_arg(p_sstart)
    add_headless_arg(p_sstart, default=False)
    add_db_arg(p_sstart)
    p_sstart.set_defaults(func=cmd_schedule)

    p_sstop = sched_sub.add_parser('stop', help='停止调度器')
    add_db_arg(p_sstop)
    p_sstop.set_defaults(func=cmd_schedule)

    # --- pokb (nested: crawl / crawl-flow / refresh) ---
    p_pokb = sub.add_parser('pokb', help='POKB 视觉爬取管理')
    pokb_sub = p_pokb.add_subparsers(dest='pokb_action', help='POKB 子命令')
    pokb_sub.required = True

    p_crawl = pokb_sub.add_parser('crawl', help='视觉爬取单页面')
    p_crawl.add_argument('--url', '-u', required=True, help='页面 URL')
    p_crawl.add_argument('--name', '-n', help='页面名称 (可选，自动推断)')
    add_headless_arg(p_crawl, default=True)
    add_browser_arg(p_crawl)
    add_db_arg(p_crawl)
    p_crawl.set_defaults(func=cmd_pokb_crawl)

    p_cflow = pokb_sub.add_parser('crawl-flow', help='视觉爬取多页面流程')
    p_cflow.add_argument('--start-url', '-s', required=True, help='起始页面 URL')
    p_cflow.add_argument('--steps', required=True, help='流程步骤，逗号分隔 (如 "点击设备管理,点击新增设备")')
    add_headless_arg(p_cflow, default=True)
    add_browser_arg(p_cflow)
    add_db_arg(p_cflow)
    p_cflow.set_defaults(func=cmd_pokb_crawl_flow)

    p_refresh = pokb_sub.add_parser('refresh', help='刷新过期 POKB 条目')
    p_refresh.add_argument('--days', '-d', type=int, default=7, help='过期天数 (默认 7)')
    add_headless_arg(p_refresh, default=True)
    add_browser_arg(p_refresh)
    add_db_arg(p_refresh)
    p_refresh.set_defaults(func=cmd_pokb_refresh)

    # --- report ---
    p_rpt = sub.add_parser('report', help='生成测试报告 (HTML/PDF)')
    p_rpt.add_argument('--plan-id', '-p', help='计划编号 (生成计划执行报告)')
    p_rpt.add_argument('--defects', action='store_true', help='生成缺陷汇总报告')
    p_rpt.add_argument('--days', '-d', type=int, default=7, help='缺陷统计天数 (默认 7)')
    p_rpt.add_argument('--format', '-f', choices=['html', 'pdf'], default='html',
                       help='报告格式 (默认 html)')
    p_rpt.add_argument('--output', '-o', help='输出文件路径')
    add_db_arg(p_rpt)
    p_rpt.set_defaults(func=cmd_report)

    # --- analytics ---
    p_anz = sub.add_parser('analytics', help='趋势分析与统计')
    p_anz.add_argument('--days', '-d', type=int, default=30, help='统计天数 (默认 30)')
    p_anz.add_argument('--format', '-f', choices=['table', 'json'], default='table',
                       help='输出格式 (默认 table)')
    add_db_arg(p_anz)
    p_anz.set_defaults(func=cmd_analytics)

    # --- agent ---
    from src.cli.commands.agent_cmd import register_agent_parser
    register_agent_parser(sub)

    args = parser.parse_args()
    args.func(args)


def _cmd_dashboard(args):
    """Launch the Streamlit web dashboard."""
    import subprocess as _sp
    import sys as _sys
    from pathlib import Path as _Path

    app_path = _Path(__file__).resolve().parent / "src" / "ui" / "app.py"
    if not app_path.exists():
        print(f"错误: 找不到 dashboard 入口: {app_path}")
        _sys.exit(1)

    print(f"启动 Web 管理台: http://localhost:{args.port}")
    _sp.run([
        _sys.executable, "-m", "streamlit", "run",
        str(app_path),
        "--server.port", str(args.port),
        "--server.headless", "true",
        "--browser.serverAddress", "localhost",
    ])


if __name__ == '__main__':
    main()
