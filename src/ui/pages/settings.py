"""System settings page — LLM config, platform config, and device management."""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

import streamlit as st

from src.ui.components import section_header
from src.utils.config import BASE_DIR as _PROJECT_ROOT


def show():
    st.title("⚙️ 系统设置")

    tab_llm, tab_platform, tab_device = st.tabs([
        "🤖 LLM 配置", "🌐 平台配置", "📱 设备管理",
    ])

    with tab_llm:
        _render_llm_config()

    with tab_platform:
        _render_platform_config()

    with tab_device:
        _render_device_management()


# ── LLM Config Tab ───────────────────────────────────────────


def _render_llm_config():
    from src.utils.config import load_config, save_config, update_env_var

    config = load_config()
    section_header("LLM 配置", "大语言模型连接参数")

    col1, col2 = st.columns(2)
    with col1:
        llm_provider = st.selectbox(
            "LLM 提供商",
            ["openai", "anthropic", "deepseek"],
            index=["openai", "anthropic", "deepseek"].index(
                os.getenv("LLM_PROVIDER", "openai")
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

    emb_provider = st.selectbox(
        "嵌入提供者",
        ["stub", "openai", "local"],
        index={"stub": 0, "openai": 1, "local": 2}.get(
            os.getenv("EMBEDDING_PROVIDER", "stub"), 0
        ),
        help="stub=伪向量(测试用), openai=text-embedding-3-small, local=BGE-M3",
        key="settings_emb_provider",
    )

    st.divider()

    col_test, col_save = st.columns([1, 3])
    with col_test:
        if st.button("🔌 测试连接", key="settings_test_llm", width="stretch"):
            _test_llm_connection(api_key, api_base, llm_model, llm_provider)
    with col_save:
        if st.button("💾 保存 LLM 配置", type="primary", key="settings_save_llm", width="stretch"):
            update_env_var("LLM_PROVIDER", llm_provider)
            update_env_var("OPENAI_API_KEY", api_key)
            update_env_var("OPENAI_BASE_URL", api_base)
            update_env_var("OPENAI_MODEL", llm_model)
            update_env_var("EMBEDDING_PROVIDER", emb_provider)
            st.success("LLM 配置已保存到 .env 文件。重新加载页面生效。")

    st.divider()

    with st.expander("👁️ Midscene 视觉 AI", expanded=False):
        _render_midscene_config(config, save_config)


def _render_midscene_config(config: dict, save_config):
    from src.utils.config import get_midscene_config, update_env_var

    mc = get_midscene_config()

    mc_enabled = st.toggle(
        "启用 Midscene 视觉测试",
        value=mc['enabled'],
        help="开启后可在执行模式中选择 AI 视觉模式",
        key="settings_midscene_enabled",
    )

    col1, col2 = st.columns(2)
    with col1:
        mc_model = st.text_input(
            "模型名称",
            value=mc['model_name'],
            key="settings_midscene_model",
        )
    with col2:
        mc_family = st.selectbox(
            "模型家族",
            ["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"],
            index=["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"].index(
                mc['model_family']
            ) if mc['model_family'] in ["qwen3.5", "qwen3.6", "doubao", "glm", "gemini", "ui-tars"] else 0,
            key="settings_midscene_family",
        )

    col_a, col_b = st.columns([3, 1])
    with col_a:
        mc_api_key = st.text_input(
            "API Key",
            type="password",
            value=mc['api_key'],
            key="settings_midscene_api_key",
        )
    with col_b:
        mc_base_url = st.text_input(
            "Base URL",
            value=mc['base_url'],
            key="settings_midscene_base_url",
        )

    col_x, col_y, col_z = st.columns(3)
    with col_x:
        mc_max_tokens = st.number_input(
            "Max Tokens", min_value=256, max_value=16384,
            value=mc['max_tokens'], step=256,
            key="settings_midscene_max_tokens",
        )
    with col_y:
        mc_temperature = st.slider(
            "Temperature", min_value=0.0, max_value=1.0,
            value=mc['temperature'], step=0.05,
            key="settings_midscene_temp",
        )
    with col_z:
        mc_timeout = st.number_input(
            "超时 (ms)", min_value=5000, max_value=120000,
            value=mc['timeout_ms'], step=5000,
            key="settings_midscene_timeout",
        )

    col_test, col_save = st.columns([1, 3])
    with col_test:
        if st.button("🔌 测试 Midscene", key="settings_test_midscene", width="stretch"):
            if not mc_api_key:
                st.error("请先输入 API Key")
            else:
                _test_midscene_connection(mc_api_key, mc_base_url, mc_model)
    with col_save:
        if st.button("💾 保存 Midscene 配置", type="primary", key="settings_save_midscene", width="stretch"):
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


# ── Platform Config Tab ───────────────────────────────────────


def _render_platform_config():
    from src.utils.config import load_config, save_config, update_env_var

    config = load_config()
    target = config.get("target", {})

    section_header("平台配置", "Web 平台地址与 Android 设备配置")

    col1, col2 = st.columns(2)
    with col1:
        web_url = st.text_input(
            "Web 平台 URL",
            value=target.get("base_url", "https://app.example.com"),
            help="被测 Web 应用的基础地址",
            key="settings_web_url",
        )
    with col2:
        web_login = st.text_input(
            "登录页 URL",
            value=target.get("login_url", ""),
            help="登录页面的完整 URL (可选，留空自动推断)",
            key="settings_web_login",
        )

    st.divider()

    android_cfg = config.get("execution", {}).get("android", {})
    st.markdown("**Android 配置**")

    col_a, col_b = st.columns(2)
    with col_a:
        android_device_id = st.text_input(
            "Android 设备 ID",
            value=android_cfg.get("device_id", ""),
            placeholder="如 HB123456 或留空自动检测",
            help="adb devices 中显示的设备序列号，留空则自动选择第一个设备",
            key="settings_android_device_id",
        )
    with col_b:
        android_platform = st.selectbox(
            "Android 平台",
            ["android", "miniprogram"],
            index=0 if android_cfg.get("platform", "android") == "android" else 1,
            help="被测 Android 应用类型",
            key="settings_android_platform",
        )

    st.divider()

    st.markdown("**执行环境**")
    col_x, col_y, col_z = st.columns(3)
    exec_cfg = config.get("execution", {})
    with col_x:
        exec_browser = st.selectbox(
            "默认浏览器",
            ["chromium", "firefox", "webkit", "edge"],
            index=["chromium", "firefox", "webkit", "edge"].index(
                exec_cfg.get("web", {}).get("default_browser", "chromium")
            ),
            key="settings_browser",
        )
    with col_y:
        exec_headless = st.toggle(
            "无头模式",
            value=exec_cfg.get("web", {}).get("headless", True),
            help="开启后浏览器在后台运行",
            key="settings_headless",
        )
    with col_z:
        exec_timeout = st.number_input(
            "默认超时 (秒)",
            min_value=5, max_value=600,
            value=exec_cfg.get("default_timeout", 60),
            key="settings_timeout",
        )

    if st.button("💾 保存平台配置", type="primary", key="settings_save_platform", width="stretch"):
        config.setdefault("target", {})
        config["target"]["base_url"] = web_url
        if web_login:
            config["target"]["login_url"] = web_login
        config.setdefault("execution", {})
        config["execution"]["default_timeout"] = exec_timeout
        config["execution"].setdefault("web", {})
        config["execution"]["web"]["default_browser"] = exec_browser
        config["execution"]["web"]["headless"] = exec_headless
        config["execution"].setdefault("android", {})
        config["execution"]["android"]["device_id"] = android_device_id
        config["execution"]["android"]["platform"] = android_platform
        save_config(config)
        st.success("平台配置已保存到 config.yaml。")


# ── Device Management Tab ─────────────────────────────────────


def _render_device_management():
    section_header("设备管理", "检测已连接的 Android 设备")

    col_refresh, col_status = st.columns([1, 3])
    with col_refresh:
        if st.button("🔄 刷新设备列表", key="settings_refresh_devices", width="stretch"):
            st.session_state["device_list"] = _detect_android_devices()

    devices = st.session_state.get("device_list", None)
    if devices is None:
        devices = _detect_android_devices()
        st.session_state["device_list"] = devices

    if not devices:
        st.warning("未检测到已连接的 Android 设备")
        st.markdown("""
**排查步骤：**
1. 确认 USB 线已连接 Android 设备
2. 设备已开启「开发者选项」→「USB 调试」
3. 在终端运行 `adb devices` 确认设备已识别
4. 如使用 WiFi 调试，确保设备与电脑在同一网络
        """)
    else:
        st.success(f"检测到 {len(devices)} 个设备")

        import pandas as pd
        rows = []
        for d in devices:
            rows.append({
                "设备 ID": d.get("serial", ""),
                "状态": d.get("state", ""),
                "型号": d.get("model", ""),
                "产品": d.get("product", ""),
                "传输 ID": d.get("transport_id", ""),
            })

        st.dataframe(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
        )

    st.divider()

    section_header("ADB 信息")
    adb_version = _get_adb_version()
    if adb_version:
        st.code(f"adb version: {adb_version}", language="text")
    else:
        st.warning("未找到 adb 命令。请安装 Android SDK Platform Tools 并确保 adb 在 PATH 中。")

    st.divider()

    section_header("通知配置")
    _render_notification_config()


def _render_notification_config():
    from src.utils.config import load_config, save_config, update_env_var

    config = load_config()
    notif_cfg = config.get("notification", {})

    webhook_url = st.text_input(
        "飞书 Webhook URL",
        type="password",
        value=os.getenv("FEISHU_WEBHOOK_URL", ""),
        help="飞书群机器人 Webhook 地址",
        key="settings_feishu_url",
    )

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
        if st.button("📩 发送测试消息", key="settings_test_feishu", width="stretch"):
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
        if st.button("💾 保存通知配置", type="primary", key="settings_save_notif", width="stretch"):
            update_env_var("FEISHU_WEBHOOK_URL", webhook_url)
            config.setdefault("notification", {})
            config["notification"]["on_plan_complete"] = on_plan
            config["notification"]["on_p0_p1_failure"] = on_failure
            config["notification"]["on_bug_created"] = on_bug
            save_config(config)
            st.success("通知配置已保存。")


# ── Helpers ───────────────────────────────────────────────────


def _detect_android_devices() -> list[dict]:
    """Detect connected Android devices via adb."""
    import subprocess
    try:
        result = subprocess.run(
            ["adb", "devices", "-l"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        lines = result.stdout.strip().split("\n")
        devices = []
        for line in lines[1:]:
            line = line.strip()
            if not line or "offline" in line:
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[1] in ("device", "unauthorized"):
                info = {"serial": parts[0], "state": parts[1]}
                for part in parts[2:]:
                    if ":" in part:
                        k, v = part.split(":", 1)
                        info[k] = v
                devices.append(info)
        return devices
    except FileNotFoundError:
        return []
    except Exception:
        return []


def _get_adb_version() -> str:
    """Get adb version string."""
    import subprocess
    try:
        result = subprocess.run(
            ["adb", "version"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        first_line = result.stdout.strip().split("\n")[0]
        return first_line
    except Exception:
        return ""


def _test_llm_connection(api_key: str, api_base: str, model: str, provider: str):
    """Ping the LLM with a simple test to verify configuration."""
    if not api_key:
        st.error("请先输入 API Key")
        return

    with st.spinner("测试 LLM 连接..."):
        try:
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
