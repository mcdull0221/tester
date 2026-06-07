"""System settings page — AI, execution, notification, and database configuration."""

import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

from src.ui.components import section_header
from src.utils.config import BASE_DIR as _PROJECT_ROOT


def show():
    st.title("⚙️ 系统设置")

    from src.utils.config import load_config, save_config, update_env_var

    config = load_config()

    # ── Section 1: AI Configuration ────────────────────────
    with st.expander("🤖 AI 配置", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            llm_provider = st.selectbox(
                "LLM 提供商",
                ["openai", "anthropic", "deepseek"],
                index=0 if os.getenv("LLM_PROVIDER", "openai") == "openai" else (
                    1 if os.getenv("LLM_PROVIDER") == "anthropic" else 2
                ),
                help="选择大语言模型提供商",
                key="settings_llm_provider",
            )
        with col2:
            llm_model = st.text_input(
                "模型名称",
                value=os.getenv("OPENAI_MODEL", "deepseek-v4-pro"),
                help="如 deepseek-v4-pro, gpt-4o, claude-sonnet-4-20250514",
                key="settings_llm_model",
            )

        col_a, col_b = st.columns([3, 1])
        with col_a:
            api_key = st.text_input(
                "API Key",
                type="password",
                value=os.getenv("OPENAI_API_KEY", ""),
                help="API 密钥（已掩码显示）",
                key="settings_api_key",
            )
        with col_b:
            api_base = st.text_input(
                "Base URL",
                value=os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com"),
                help="API 端点地址",
                key="settings_api_base",
            )

        # Embedding provider
        emb_provider = st.selectbox(
            "嵌入提供者",
            ["stub", "openai", "local"],
            index={"stub": 0, "openai": 1, "local": 2}.get(
                os.getenv("EMBEDDING_PROVIDER", "stub"), 0
            ),
            help="stub=伪向量(测试用), openai=text-embedding-3-small, local=BGE-M3",
            key="settings_emb_provider",
        )

        col_test, col_save = st.columns([1, 3])
        with col_test:
            if st.button("🔌 测试连接", key="settings_test_llm", use_container_width=True):
                _test_llm_connection(api_key, api_base, llm_model, llm_provider)
        with col_save:
            if st.button("💾 保存 AI 配置", type="primary", key="settings_save_ai", use_container_width=True):
                update_env_var("LLM_PROVIDER", llm_provider)
                update_env_var("OPENAI_API_KEY", api_key)
                update_env_var("OPENAI_BASE_URL", api_base)
                update_env_var("OPENAI_MODEL", llm_model)
                update_env_var("EMBEDDING_PROVIDER", emb_provider)
                st.success("AI 配置已保存到 .env 文件。重新加载页面生效。")

    # ── Section 1b: Midscene 视觉模型配置 ──────────────
    with st.expander("👁️ Midscene 视觉 AI", expanded=False):
        from src.utils.config import get_midscene_config

        mc = get_midscene_config()

        mc_enabled = st.toggle(
            "启用 Midscene 视觉测试",
            value=mc['enabled'],
            help="开启后可在执行模式中选择 AI 视觉模式，适合 Canvas 页面 / 频繁改版页面",
            key="settings_midscene_enabled",
        )

        col1, col2 = st.columns(2)
        with col1:
            mc_model = st.text_input(
                "模型名称",
                value=mc['model_name'],
                help="qwen3.5-plus (推荐), doubao-seed-1.6, GLM-4.6V",
                key="settings_midscene_model",
            )
        with col2:
            mc_family = st.selectbox(
                "模型家族",
                ["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"],
                index=["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"].index(mc['model_family'])
                if mc['model_family'] in ["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"]
                else 0,
                help="影响坐标解析方式",
                key="settings_midscene_family",
            )

        col_a, col_b = st.columns([3, 1])
        with col_a:
            mc_api_key = st.text_input(
                "API Key",
                type="password",
                value=mc['api_key'],
                help="阿里百炼 / 火山引擎 / 智谱 API Key",
                key="settings_midscene_api_key",
            )
        with col_b:
            mc_base_url = st.text_input(
                "Base URL",
                value=mc['base_url'],
                help="视觉模型 API 端点",
                key="settings_midscene_base_url",
            )

        col_x, col_y, col_z = st.columns(3)
        with col_x:
            mc_max_tokens = st.number_input(
                "Max Tokens",
                min_value=256,
                max_value=16384,
                value=mc['max_tokens'],
                step=256,
                key="settings_midscene_max_tokens",
            )
        with col_y:
            mc_temperature = st.slider(
                "Temperature",
                min_value=0.0,
                max_value=1.0,
                value=mc['temperature'],
                step=0.05,
                key="settings_midscene_temp",
            )
        with col_z:
            mc_timeout = st.number_input(
                "超时 (ms)",
                min_value=5000,
                max_value=120000,
                value=mc['timeout_ms'],
                step=5000,
                key="settings_midscene_timeout",
            )

        col_test, col_save = st.columns([1, 3])
        with col_test:
            if st.button("🔌 测试 Midscene 连接", key="settings_test_midscene", use_container_width=True):
                if not mc_api_key:
                    st.error("请先输入 API Key")
                else:
                    _test_midscene_connection(mc_api_key, mc_base_url, mc_model)
        with col_save:
            if st.button("💾 保存 Midscene 配置", type="primary", key="settings_save_midscene", use_container_width=True):
                update_env_var("MIDSCENE_ENABLED", str(mc_enabled))
                update_env_var("MIDSCENE_MODEL_NAME", mc_model)
                update_env_var("MIDSCENE_MODEL_BASE_URL", mc_base_url)
                update_env_var("MIDSCENE_MODEL_API_KEY", mc_api_key)
                update_env_var("MIDSCENE_MODEL_FAMILY", mc_family)
                update_env_var("MIDSCENE_MAX_TOKENS", str(mc_max_tokens))
                config.setdefault("midscene", {})
                config["midscene"]["enabled"] = mc_enabled
                config["midscene"]["model_name"] = mc_model
                config["midscene"]["base_url"] = mc_base_url
                config["midscene"]["api_key"] = mc_api_key
                config["midscene"]["model_family"] = mc_family
                config["midscene"]["max_tokens"] = mc_max_tokens
                config["midscene"]["temperature"] = mc_temperature
                config["midscene"]["timeout_ms"] = mc_timeout
                save_config(config)
                st.success("Midscene 配置已保存。")

    # ── Section 2: Execution Configuration ──────────────────
    with st.expander("▶️ 执行配置", expanded=False):
        exec_cfg = config.get("execution", {})
        web_cfg = exec_cfg.get("web", {})

        col1, col2, col3 = st.columns(3)
        with col1:
            default_browser = st.selectbox(
                "默认浏览器",
                ["chromium", "firefox", "webkit", "edge"],
                index=["chromium", "firefox", "webkit", "edge"].index(
                    web_cfg.get("default_browser", "chromium")
                ),
                key="settings_browser",
            )
        with col2:
            headless = st.toggle(
                "无头模式",
                value=web_cfg.get("headless", True),
                help="开启后浏览器在后台运行",
                key="settings_headless",
            )
        with col3:
            slow_mo = st.number_input(
                "操作间隔 (ms)",
                min_value=0,
                max_value=2000,
                value=web_cfg.get("slow_mo", 0),
                step=100,
                help="调试时可设为 500ms 观察操作过程",
                key="settings_slow_mo",
            )

        col_a, col_b = st.columns(2)
        with col_a:
            viewport_w = st.number_input(
                "视口宽度",
                min_value=320,
                max_value=3840,
                value=web_cfg.get("viewport_width", 1920),
                key="settings_vp_w",
            )
        with col_b:
            viewport_h = st.number_input(
                "视口高度",
                min_value=240,
                max_value=2160,
                value=web_cfg.get("viewport_height", 1080),
                key="settings_vp_h",
            )

        col_x, col_y, col_z = st.columns(3)
        with col_x:
            timeout = st.number_input(
                "默认超时 (秒)",
                min_value=5,
                max_value=600,
                value=exec_cfg.get("default_timeout", 60),
                key="settings_timeout",
            )
        with col_y:
            max_retries = st.number_input(
                "最大重试次数",
                min_value=0,
                max_value=10,
                value=exec_cfg.get("max_retries", 3),
                key="settings_retries",
            )
        with col_z:
            max_workers = st.number_input(
                "并发 Worker 数",
                min_value=1,
                max_value=16,
                value=exec_cfg.get("max_workers", 4),
                key="settings_workers",
            )

        if st.button("💾 保存执行配置", type="primary", key="settings_save_exec", use_container_width=True):
            config.setdefault("execution", {})
            config["execution"]["default_timeout"] = timeout
            config["execution"]["max_retries"] = max_retries
            config["execution"]["max_workers"] = max_workers
            config["execution"].setdefault("web", {})
            config["execution"]["web"]["default_browser"] = default_browser
            config["execution"]["web"]["headless"] = headless
            config["execution"]["web"]["viewport_width"] = viewport_w
            config["execution"]["web"]["viewport_height"] = viewport_h
            config["execution"]["web"]["slow_mo"] = slow_mo
            save_config(config)
            st.success("执行配置已保存到 config.yaml。")

    # ── Section 3: Notification Configuration ───────────────
    with st.expander("🔔 通知配置", expanded=False):
        webhook_url = st.text_input(
            "飞书 Webhook URL",
            type="password",
            value=os.getenv("FEISHU_WEBHOOK_URL", ""),
            help="飞书群机器人 Webhook 地址",
            key="settings_feishu_url",
        )

        notif_cfg = config.get("notification", {})
        col1, col2, col3 = st.columns(3)
        with col1:
            on_plan = st.toggle(
                "计划完成通知",
                value=notif_cfg.get("on_plan_complete", True),
                key="settings_notif_plan",
            )
        with col2:
            on_failure = st.toggle(
                "P0/P1 失败通知",
                value=notif_cfg.get("on_p0_p1_failure", True),
                key="settings_notif_fail",
            )
        with col3:
            on_bug = st.toggle(
                "缺陷创建通知",
                value=notif_cfg.get("on_bug_created", True),
                key="settings_notif_bug",
            )

        col_test, col_save = st.columns([1, 3])
        with col_test:
            if st.button("📩 发送测试消息", key="settings_test_feishu", use_container_width=True):
                if not webhook_url:
                    st.error("请先输入 Webhook URL")
                else:
                    try:
                        from src.integrations.feishu_client import FeishuNotifier
                        notifier = FeishuNotifier(webhook_url=webhook_url)
                        result = notifier.test_message("Web 管理台连接测试")
                        if result:
                            st.success("测试消息已发送，请检查飞书群。")
                        else:
                            st.warning("消息发送返回空响应，请检查 Webhook URL。")
                    except Exception as e:
                        st.error(f"发送失败: {e}")
        with col_save:
            if st.button("💾 保存通知配置", type="primary", key="settings_save_notif", use_container_width=True):
                update_env_var("FEISHU_WEBHOOK_URL", webhook_url)
                config.setdefault("notification", {})
                config["notification"]["on_plan_complete"] = on_plan
                config["notification"]["on_p0_p1_failure"] = on_failure
                config["notification"]["on_bug_created"] = on_bug
                save_config(config)
                st.success("通知配置已保存。")

    # ── Section 4: Database Management ──────────────────────
    with st.expander("🗄️ 数据库管理", expanded=False):
        db_path = _PROJECT_ROOT / "data" / "platform.db"
        doc_db_path = _PROJECT_ROOT / "data" / "doc_index.db"
        chroma_dir = _PROJECT_ROOT / "data" / "chroma_db"

        col1, col2, col3 = st.columns(3)
        with col1:
            db_size = _format_size(_file_size(db_path))
            st.metric("主数据库", db_size, help=str(db_path))
        with col2:
            doc_size = _format_size(_file_size(doc_db_path))
            st.metric("文档索引库", doc_size, help=str(doc_db_path))
        with col3:
            chroma_size = _format_size(_dir_size(chroma_dir))
            st.metric("向量数据库", chroma_size, help=str(chroma_dir))

        st.caption(f"主数据库路径: `{db_path}`")

        col_backup, col_reset = st.columns(2)
        with col_backup:
            if st.button("📦 备份数据库", key="settings_backup", use_container_width=True):
                try:
                    backup_dir = _PROJECT_ROOT / "data" / "backups"
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    backup_path = backup_dir / f"platform_{ts}.db"
                    if db_path.exists():
                        shutil.copy2(db_path, backup_path)
                        st.success(f"数据库已备份到: {backup_path.name}")
                    else:
                        st.warning("数据库文件不存在，无需备份。")
                except Exception as e:
                    st.error(f"备份失败: {e}")

        with col_reset:
            if st.button("🔄 重置数据库", key="settings_reset", type="secondary",
                         use_container_width=True, help="⚠️ 此操作不可逆"):
                st.session_state["settings_reset_confirm"] = True

        if st.session_state.get("settings_reset_confirm"):
            st.error("⚠️ 确认要重置数据库吗？所有数据将丢失！")
            col_yes, col_no = st.columns(2)
            with col_yes:
                if st.button("✅ 确认重置", key="settings_reset_yes", use_container_width=True):
                    try:
                        for p in [db_path, doc_db_path]:
                            if p.exists():
                                p.unlink()
                        st.success("数据库已重置。请重新启动应用。")
                        st.session_state["settings_reset_confirm"] = False
                    except Exception as e:
                        st.error(f"重置失败: {e}")
            with col_no:
                if st.button("❌ 取消", key="settings_reset_no", use_container_width=True):
                    st.session_state["settings_reset_confirm"] = False
                    st.rerun()

        # Recent backups
        backup_dir = _PROJECT_ROOT / "data" / "backups"
        if backup_dir.exists():
            backups = sorted(backup_dir.glob("platform_*.db"), reverse=True)[:5]
            if backups:
                st.caption(f"最近备份 ({len(backups)} 个):")
                for bp in backups:
                    size = _format_size(bp.stat().st_size)
                    mtime = datetime.fromtimestamp(bp.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                    st.caption(f"  • {bp.name} ({size}, {mtime})")


# ── Helpers ──────────────────────────────────────────────────

def _test_llm_connection(api_key: str, api_base: str, model: str, provider: str):
    """Ping the LLM with a simple test to verify configuration."""
    if not api_key:
        st.error("请先输入 API Key")
        return

    with st.spinner("测试 LLM 连接..."):
        try:
            # Temporarily set env for the test
            old_key = os.environ.get("OPENAI_API_KEY", "")
            old_base = os.environ.get("OPENAI_BASE_URL", "")
            os.environ["OPENAI_API_KEY"] = api_key
            os.environ["OPENAI_BASE_URL"] = api_base
            os.environ["OPENAI_MODEL"] = model

            from src.ai.llm_client import LLMClient
            client = LLMClient()
            response = client.chat(
                system="你是一个测试助手。",
                user="回复'OK'即可，无需多余内容。",
                max_tokens=10,
                temperature=0.0,
            )
            st.success(f"✅ 连接成功！响应: {response[:100]}")
        except Exception as e:
            st.error(f"❌ 连接失败: {e}")
        finally:
            # Restore env
            if old_key:
                os.environ["OPENAI_API_KEY"] = old_key
            elif "OPENAI_API_KEY" in os.environ:
                del os.environ["OPENAI_API_KEY"]
            if old_base:
                os.environ["OPENAI_BASE_URL"] = old_base
            elif "OPENAI_BASE_URL" in os.environ:
                del os.environ["OPENAI_BASE_URL"]


def _test_midscene_connection(api_key: str, base_url: str, model: str):
    """Test Midscene visual model API connectivity."""
    import json
    from urllib import request, error as urllib_error

    with st.spinner("测试 Midscene 视觉模型连接..."):
        try:
            url = f"{base_url.rstrip('/')}/chat/completions"
            payload = json.dumps({
                "model": model,
                "messages": [
                    {"role": "user", "content": [
                        {"type": "text", "text": "回复'OK'即可，无需多余内容。"}
                    ]}
                ],
                "max_tokens": 10,
                "temperature": 0.0,
            }).encode("utf-8")

            req = request.Request(url, data=payload, method="POST")
            req.add_header("Content-Type", "application/json")
            req.add_header("Authorization", f"Bearer {api_key}")
            req.add_header("Accept", "application/json")

            resp = request.urlopen(req, timeout=15)
            data = json.loads(resp.read().decode("utf-8"))
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            st.success(f"✅ Midscene 视觉模型连接成功！响应: {content[:100]}")
        except urllib_error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            st.error(f"❌ API 返回 HTTP {e.code}: {err_body[:300]}")
        except Exception as e:
            st.error(f"❌ 连接失败: {e}")


def _file_size(path: Path) -> int:
    """Return file size in bytes, or 0 if not found."""
    try:
        return path.stat().st_size
    except (OSError, FileNotFoundError):
        return 0


def _dir_size(path: Path) -> int:
    """Return total size of directory contents in bytes."""
    try:
        if not path.exists():
            return 0
        return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except (OSError, PermissionError):
        return 0


def _format_size(size_bytes: int) -> str:
    """Format bytes to human-readable string."""
    if size_bytes == 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"
