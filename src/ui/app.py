"""Streamlit Web Dashboard — Main application entry point.

Usage:
    streamlit run src/ui/app.py
    python -m streamlit run src/ui/app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is on path (for running from any directory)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

# Load environment variables BEFORE any project imports
from dotenv import load_dotenv
load_dotenv(override=True)
load_dotenv(".env.vl", override=True)
load_dotenv(".env.midscene", override=True)

import streamlit as st

from src.ui.components import inject_global_css

st.set_page_config(
    page_title="智能体自动化测试平台",
    page_icon="🧪",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Inject Global CSS ──────────────────────────────────────

inject_global_css()

# ── Sidebar Navigation ──────────────────────────────────────

st.sidebar.markdown(
    '<div style="padding:0.5rem 0;font-size:1.15rem;font-weight:700;'
    'color:#E2E8F0;letter-spacing:-0.01em;">'
    '智能体自动化测试平台</div>',
    unsafe_allow_html=True,
)
st.sidebar.caption("v1.0 · AI-Driven Testing")

# Platform health quick view
try:
    from src.utils.config import load_config
    config = load_config()
    from src.utils.config import validate_config
    issues = validate_config()
    errors = [i for i in issues if i.level == "error"]
    warnings = [i for i in issues if i.level == "warning"]
    if errors:
        st.sidebar.error(f"⚡ {len(errors)} 配置错误")
    elif warnings:
        st.sidebar.warning(f"⚠️ {len(warnings)} 配置警告")
    else:
        st.sidebar.success("✅ 配置正常")
except Exception:
    pass

# Navigation
# Support cross-page navigation from dashboard KPI clicks
if "nav_page" in st.session_state and st.session_state["nav_page"]:
    page = st.session_state["nav_page"]
    st.session_state["nav_page"] = ""  # consume once
else:
        page = st.sidebar.radio(
        "导航",
        ["📊 仪表板", "🚀 新建探索", "🗺️ 探索地图", "📋 测试用例", "📜 执行历史", "📊 测试报告", "📚 知识库", "⚙️ 系统设置"],
        label_visibility="collapsed",
    )

# Always show sidebar radio for visual consistency
st.session_state["current_page"] = page

st.sidebar.divider()

# ── Page Routing ────────────────────────────────────────────

page_map = {
    "📊 仪表板": "src.ui.pages.dashboard",
    "🚀 新建探索": "src.ui.pages.new_exploration",
    "🗺️ 探索地图": "src.ui.pages.exploration_map",
    "📋 测试用例": "src.ui.pages.cases",
    "📜 执行历史": "src.ui.pages.history",
    "📊 测试报告": "src.ui.pages.report",
    "📚 知识库": "src.ui.pages.knowledge",
    "⚙️ 系统设置": "src.ui.pages.settings",
}

module_name = page_map.get(page)
if module_name:
    try:
        page_module = __import__(module_name, fromlist=["show"])
        page_module.show()
    except ModuleNotFoundError as e:
        st.error(f"页面模块未找到: {e}")
    except Exception as e:
        st.error(f"页面加载失败: {e}")
else:
    st.title("智能体自动化测试平台")
    st.write("欢迎使用 Web 管理台。请从左侧选择功能。")
