"""Feishu CLI commands — test notification + WebSocket daemon."""

import signal
import sys
import time

# Windows GBK 编码兼容：强制 stdout 使用 UTF-8
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from src.utils.config import load_config
from src.utils.logger import setup_logger


def cmd_feishu_test(args):
    """Send a test message to Feishu webhook."""
    config = load_config()
    setup_logger(level='INFO')

    from src.integrations.feishu_client import FeishuNotifier

    notifier = FeishuNotifier()

    if not notifier.is_configured:
        print("飞书 Webhook 未配置 (FEISHU_WEBHOOK_URL 未设置)")
        print("提示: 设置环境变量 FEISHU_WEBHOOK_URL 以启用飞书通知")
        return

    print("正在发送测试消息到飞书...")
    msg_id = notifier.send_text(
        args.message or "🧪 这是一条来自自动化测试平台的测试消息"
    )
    if msg_id:
        print(f"测试消息发送成功: msg_id={msg_id}")
    else:
        print("测试消息发送失败 (检查 Webhook URL 和网络连接)")


def cmd_feishu_listen(args):
    """Start the Feishu WebSocket event daemon.

    Receives:
    - Card button clicks (accept / reopen) via card.action.trigger
    - Bitable record changes via drive.file.bitable_record_changed_v1

    Requires FEISHU_APP_ID and FEISHU_APP_SECRET.
    """
    import threading

    setup_logger(level='INFO')

    from src.integrations.feishu_app_client import FeishuAppClient
    from src.integrations.bitable_sync import BitableSyncService

    app = FeishuAppClient()
    if not app.is_configured:
        print("❌ 飞书应用未配置")
        print("   请设置环境变量: FEISHU_APP_ID, FEISHU_APP_SECRET")
        print("   获取方式: https://open.feishu.cn → 创建企业自建应用")
        return

    db_path = getattr(args, 'db', None) or "data/platform.db"
    bitable = BitableSyncService(app_client=app, db_path=db_path)

    # ── Event Handlers ────────────────────────────────────
    from src.engines.defect_loop import DefectLoopEngine

    loop_engine = DefectLoopEngine(db_path=db_path)

    def handle_card_action(event: dict) -> None:
        """Handle card button clicks (card.action.trigger events)."""
        import json as _json_mod

        # Debug: print raw event structure for troubleshooting
        print(f"\n📨 [card.action.trigger] 收到事件:")
        print(f"   event keys: {list(event.keys())}")

        # Show chat_id for FEISHU_CHAT_ID configuration
        chat_id = (
            event.get("context", {}).get("chat_id", "")
            or event.get("chat_id", "")
            or event.get("open_chat_id", "")
        )
        if chat_id:
            print(f"💡 检测到群聊 ID: {chat_id}")

        # Extract action value — handle multiple event structures
        action_raw = event.get("action", {})
        if isinstance(action_raw, str):
            action_raw = _json_mod.loads(action_raw)

        action_value = action_raw.get("value", "") if isinstance(action_raw, dict) else str(action_raw)
        print(f"   action_value type={type(action_value).__name__}, raw={str(action_value)[:100]}")

        # Parse the button payload (may be JSON string, double-encoded, or already dict)
        if isinstance(action_value, str):
            try:
                payload = _json_mod.loads(action_value)
            except (_json_mod.JSONDecodeError, TypeError):
                print(f"   ⚠️ 无法解析 action_value: {action_value[:100]}")
                return
            # Feishu sometimes double-encodes the value: json.loads returns a str
            if isinstance(payload, str):
                try:
                    payload = _json_mod.loads(payload)
                except (_json_mod.JSONDecodeError, TypeError):
                    print(f"   ⚠️ 二次解析失败: {payload[:100]}")
                    return
        elif isinstance(action_value, dict):
            payload = action_value
        else:
            print(f"   ⚠️ action_value 类型异常: {type(action_value)}")
            return

        if not isinstance(payload, dict):
            print(f"   ⚠️ payload 不是 dict: {type(payload)}")
            return

        action = payload.get("action", "")
        bug_id = payload.get("bug_id", "")
        print(f"   action={action}, bug_id={bug_id}")
        if not bug_id:
            return

        # Extract operator info for Bitable handler tracking
        operator = event.get("operator", {})
        if isinstance(operator, dict):
            operator_id = operator.get("open_id", "") or operator.get("user_id", "")
        else:
            operator_id = ""

        # Resolve operator name from open_id
        operator_name = app.get_user_name(operator_id) if operator_id else ""

        if action == "accept":
            print(f"📥 收到验收请求: {bug_id}" +
                  (f" (来自: {operator_name})" if operator_name else ""))
            # Update local status to 已修复 first
            from src.storage.defect_store import DefectStore
            store = DefectStore(db_path)
            try:
                defect = store.get(bug_id)
                if defect and defect.get("status") not in ("已修复", "待验收", "已关闭"):
                    try:
                        store.update_status(bug_id, "已修复")
                        print(f"   {bug_id} 状态: → 已修复")
                    except ValueError:
                        pass  # Transition not allowed, skip
            finally:
                store.close()
            # Run acceptance (re-runs the associated test case)
            loop_engine.handle_fix(bug_id)
            # Sync to Bitable: status → 已修复, handler → operator name
            if bitable.is_configured:
                try:
                    bitable.update_defect_status(bug_id, "已修复", handler=operator_name)
                except Exception as e:
                    print(f"   ⚠️ Bitable 状态同步失败: {e}")
        elif action == "reopen":
            print(f"📥 收到重新打开请求: {bug_id}" +
                  (f" (来自: {operator_name})" if operator_name else ""))
            from src.storage.defect_store import DefectStore
            store = DefectStore(db_path)
            try:
                store.update_status(bug_id, "新建")
                print(f"   {bug_id} 状态: → 新建")
            except Exception as e:
                print(f"   ❌ 状态更新失败: {e}")
            finally:
                store.close()
            # Sync to Bitable: status → 新建, handler → operator name
            if bitable.is_configured:
                try:
                    bitable.update_defect_status(bug_id, "新建", handler=operator_name)
                except Exception as e:
                    print(f"   ⚠️ Bitable 状态同步失败: {e}")
        else:
            print(f"📥 未知操作: {action} for {bug_id}")

    def handle_bitable_change(event: dict) -> None:
        """Handle Bitable record changes (drive.file.bitable_record_changed_v1 events).

        The event's action_list contains changed records with record_id + action.
        """
        action_list = event.get("action_list", [])
        for record_action in action_list:
            record_id = record_action.get("record_id", "")
            if not record_id:
                continue
            # Wrap in format expected by BitableSyncService.handle_record_changed
            wrapped = {"record_id": record_id}
            bug_id = bitable.handle_record_changed(wrapped)
            if bug_id:
                action_type = record_action.get("action", "UNKNOWN")
                print(f"📥 Bitable 变更 ({action_type}): {bug_id}")

    event_handlers = {
        "card.action.trigger": handle_card_action,
        "drive.file.bitable_record_changed_v1": handle_bitable_change,
    }

    # ── Startup ───────────────────────────────────────────
    print("=" * 60)
    print("🚀 飞书事件监听守护进程")
    print(f"   App ID: {app._app_id[:12]}***")
    print(f"   DB: {db_path}")
    if bitable.is_configured:
        print(f"   Bitable: 已配置")
        bitable.ensure_table_schema()
    else:
        print(f"   Bitable: 未配置 (多维表格同步禁用)")
    print(f"   事件类型: {', '.join(event_handlers)}")
    print("=" * 60)
    print("   按 Ctrl+C 停止...")
    print()

    # Start WebSocket in background thread (SDK's start() blocks)
    ws_started = threading.Event()
    ws_error: Exception | None = None

    def _run_ws():
        nonlocal ws_error
        try:
            ws_started.set()
            app.start(event_handlers)
        except Exception as e:
            ws_error = e
            ws_started.set()

    ws_thread = threading.Thread(
        target=_run_ws, daemon=True, name="feishu-ws"
    )
    ws_thread.start()

    # Wait for WebSocket to connect (or fail)
    ws_started.wait(timeout=15)
    if ws_error:
        print(f"❌ WebSocket 连接失败: {ws_error}")
        return

    if not ws_thread.is_alive():
        print("❌ WebSocket 线程意外退出")
        return

    print("✅ 已连接到飞书 WebSocket")

    # ── Main Loop: keep alive + periodic Bitable sync ──────
    stop_requested = False

    def _on_signal(signum, frame):
        nonlocal stop_requested
        if not stop_requested:
            print("\n⏸  收到停止信号，正在关闭...")
            stop_requested = True

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    interval = getattr(args, 'interval', 60)
    last_sync = time.time()

    try:
        while not stop_requested and ws_thread.is_alive():
            time.sleep(1)

            # Periodic Bitable sync
            if bitable.is_configured and (time.time() - last_sync) >= interval:
                last_sync = time.time()
                try:
                    pushed = bitable.push_all_open()
                    if pushed > 0:
                        print(f"🔄 Bitable 定期同步: {pushed} 条")
                except Exception as e:
                    print(f"⚠️  Bitable 定期同步失败: {e}")

    except KeyboardInterrupt:
        pass
    finally:
        stop_requested = True
        app.stop()
        app.close()
        ws_thread.join(timeout=5)
        print("👋 守护进程已退出")
