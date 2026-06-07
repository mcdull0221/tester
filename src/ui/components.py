"""Shared UI components — KPI cards, status badges, global CSS, and formatting helpers.

Provides a consistent design system across all Streamlit pages:
- Global CSS injection (card styling, metrics, tables, expanders, buttons)
- KPI metric rows with visual hierarchy
- Status badges with semantic color coding
- Styled section headers
- Card container for grouping content
"""

from __future__ import annotations

import streamlit as st

# ── Global CSS Injection ─────────────────────────────────────


def inject_global_css() -> None:
    """Inject global CSS for professional dark-theme styling.

    Call once at app startup. Applies to all pages.
    """
    st.markdown(
        """
<style>
/* ============================================================
   Global Design System — Dark Mode Professional Dashboard
   ============================================================ */

/* ── Typography ─────────────────────────────────────────── */
h1 { font-weight: 700 !important; letter-spacing: -0.02em; }
h2 { font-weight: 600 !important; }
h3 { font-weight: 600 !important; color: #94A3B8 !important;
     font-size: 0.95rem !important; text-transform: uppercase;
     letter-spacing: 0.05em; margin-bottom: 0.75rem; }

/* ── Metric Cards ──────────────────────────────────────── */
[data-testid="stMetric"] {
    background: linear-gradient(135deg, #1E293B 0%, #1A2332 100%);
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 1.25rem 1.25rem 0.75rem 1.25rem;
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
[data-testid="stMetric"]:hover {
    border-color: #06B6D4;
    box-shadow: 0 0 0 1px rgba(6, 182, 212, 0.15);
}
[data-testid="stMetric"] label {
    color: #94A3B8 !important;
    font-size: 0.75rem !important;
    font-weight: 500 !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
[data-testid="stMetric"] [data-testid="stMetricValue"] {
    font-size: 1.75rem !important;
    font-weight: 700 !important;
    color: #F1F5F9 !important;
}
[data-testid="stMetric"] [data-testid="stMetricDelta"] {
    color: #64748B !important;
    font-size: 0.8rem;
}

/* ── DataFrames / Tables ───────────────────────────────── */
[data-testid="stDataFrame"] {
    border: 1px solid #334155;
    border-radius: 8px;
    overflow: hidden;
}
[data-testid="stDataFrame"] th {
    background: #1E293B !important;
    color: #94A3B8 !important;
    font-weight: 600 !important;
    font-size: 0.75rem !important;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    padding: 0.6rem 0.75rem !important;
    border-bottom: 1px solid #334155 !important;
}
[data-testid="stDataFrame"] td {
    padding: 0.5rem 0.75rem !important;
    border-bottom: 1px solid #1E293B !important;
    font-size: 0.875rem;
}
[data-testid="stDataFrame"] tbody tr:hover {
    background: rgba(6, 182, 212, 0.05) !important;
}

/* ── Expanders ──────────────────────────────────────────── */
[data-testid="stExpander"] {
    border: 1px solid #334155 !important;
    border-radius: 10px !important;
    background: #1E293B !important;
    margin-bottom: 0.5rem;
    overflow: hidden;
}
[data-testid="stExpander"] details summary {
    padding: 0.75rem 1rem !important;
    font-weight: 500;
    color: #E2E8F0 !important;
    background: #1A2332;
}
[data-testid="stExpander"] details summary:hover {
    background: #1E293B;
    color: #06B6D4 !important;
}
[data-testid="stExpander"] details[open] summary {
    border-bottom: 1px solid #334155;
}

/* ── Buttons ────────────────────────────────────────────── */
.stButton > button {
    border-radius: 8px !important;
    font-weight: 500 !important;
    font-size: 0.85rem !important;
    padding: 0.45rem 1rem !important;
    transition: all 0.15s ease !important;
    border: 1px solid #334155 !important;
    background: #1E293B !important;
    color: #E2E8F0 !important;
}
.stButton > button:hover {
    border-color: #06B6D4 !important;
    color: #06B6D4 !important;
    background: rgba(6, 182, 212, 0.08) !important;
}
.stButton > button[kind="primary"] {
    background: #06B6D4 !important;
    border-color: #06B6D4 !important;
    color: #0B1121 !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"]:hover {
    background: #0891B2 !important;
    border-color: #0891B2 !important;
    color: #0B1121 !important;
    box-shadow: 0 0 16px rgba(6, 182, 212, 0.3);
}
/* Disabled buttons */
.stButton > button:disabled {
    opacity: 0.35;
    cursor: not-allowed;
}

/* ── Inputs / Selects / Text Areas ──────────────────────── */
[data-testid="stTextInput"] input,
[data-testid="stSelectbox"] > div,
.stTextArea textarea,
.stNumberInput input {
    border-radius: 8px !important;
    border-color: #334155 !important;
    background: #0F172A !important;
    color: #E2E8F0 !important;
}
[data-testid="stTextInput"] input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {
    border-color: #06B6D4 !important;
    box-shadow: 0 0 0 1px rgba(6, 182, 212, 0.2) !important;
}

/* ── Selectbox dropdown ─────────────────────────────────── */
[data-testid="stSelectbox"] {
    border-radius: 8px;
}

/* ── Sidebar ─────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background: #0B1121 !important;
    border-right: 1px solid #1E293B;
}
[data-testid="stSidebar"] [data-testid="stMarkdown"] h3 {
    color: #64748B !important;
    font-size: 0.7rem !important;
    letter-spacing: 0.08em;
}

/* ── Radio buttons (navigation) ─────────────────────────── */
[data-testid="stSidebar"] [role="radiogroup"] label {
    padding: 0.5rem 0.75rem !important;
    border-radius: 8px !important;
    margin: 2px 0 !important;
    transition: background 0.15s ease;
    color: #94A3B8 !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: rgba(6, 182, 212, 0.08) !important;
    color: #06B6D4 !important;
}
[data-testid="stSidebar"] [role="radiogroup"] label[data-selected="true"] {
    background: rgba(6, 182, 212, 0.15) !important;
    color: #06B6D4 !important;
    font-weight: 600;
}

/* ── Tabs ────────────────────────────────────────────────── */
.stTabs [role="tab"] {
    color: #64748B !important;
    font-weight: 500;
    padding: 0.5rem 1rem !important;
    border-radius: 8px 8px 0 0 !important;
}
.stTabs [role="tab"][aria-selected="true"] {
    color: #06B6D4 !important;
    border-bottom: 2px solid #06B6D4 !important;
}

/* ── Dividers ────────────────────────────────────────────── */
hr {
    border-color: #1E293B !important;
    margin: 1.5rem 0 !important;
}

/* ── Code blocks (logs, JSON previews) ─────────────────── */
code, pre, .stCodeBlock {
    background: #0B1121 !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    color: #A5B4FC !important;
    font-size: 0.8rem;
}

/* ── Progress bars ──────────────────────────────────────── */
.stProgress > div > div {
    background: linear-gradient(90deg, #06B6D4, #10B981) !important;
}

/* ── Spinner ────────────────────────────────────────────── */
.stSpinner {
    border-top-color: #06B6D4 !important;
}

/* ── Checkboxes & Radios ────────────────────────────────── */
[data-testid="stCheckbox"] label {
    color: #94A3B8 !important;
}

/* ── Success / Info / Warning / Error messages ──────────── */
[data-testid="stSuccess"], [data-testid="stInfo"],
[data-testid="stWarning"], [data-testid="stError"] {
    border-radius: 8px !important;
}

/* ── Form borders ────────────────────────────────────────── */
[data-testid="stForm"] {
    border: 1px solid #334155 !important;
    border-radius: 12px !important;
    padding: 1.5rem !important;
    background: linear-gradient(135deg, #1A2332 0%, #111A28 100%) !important;
}

/* ── Tooltips ───────────────────────────────────────────── */
[data-testid="stTooltip"] {
    background: #1E293B !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    color: #E2E8F0 !important;
}

/* ── Caption text ───────────────────────────────────────── */
.stCaption {
    color: #64748B !important;
    font-size: 0.8rem;
}

/* ── Toast close button ─────────────────────────────────── */
button[data-testid="stBaseButton-closeToastBtn"] {
    color: #94A3B8 !important;
}
</style>
""",
        unsafe_allow_html=True,
    )


# ── KPI Components ────────────────────────────────────────────


def kpi_card(label: str, value, delta: str | None = None, *, help: str = "") -> None:
    """Render a single KPI metric card with styled appearance."""
    st.metric(label=label, value=value, delta=delta, help=help or None)


def kpi_row(metrics: list[tuple[str, object, str | None]]) -> None:
    """Render a row of equally-spaced KPI cards.

    Args:
        metrics: List of (label, value, delta_or_None) tuples.
    """
    cols = st.columns(len(metrics))
    for col, (label, value, delta) in zip(cols, metrics):
        with col:
            kpi_card(label, value, delta)


# ── Status & Badges ───────────────────────────────────────────


def status_badge(status: str) -> str:
    """Return display label with semantic indicator for a status value.

    Maps Chinese status labels to display-friendly strings
    with consistent color prefix indicators.
    """
    _MAP = {
        # Case status
        "启用": "● 启用",
        "禁用": "○ 禁用",
        "废弃": "◌ 废弃",
        # Execution result
        "通过": "● 通过",
        "失败": "● 失败",
        "跳过": "○ 跳过",
        "错误": "● 错误",
        # Defect status
        "新建": "◉ 新建",
        "已确认": "◉ 已确认",
        "已修复": "● 已修复",
        "已关闭": "◌ 已关闭",
        "待验收": "◉ 待验收",
        "修复中": "◉ 修复中",
        # Plan status
        "待执行": "◉ 待执行",
        "执行中": "◉ 执行中",
        "已完成": "● 已完成",
        # Review status
        "评审通过": "● 评审通过",
        "需修改": "◉ 需修改",
        "评审不通过": "● 评审不通过",
        "待评审": "◉ 待评审",
    }
    return _MAP.get(status, f"· {status}")


# ── Section Headers ───────────────────────────────────────────


def section_header(title: str, description: str = "") -> None:
    """Render a consistent section header with optional subtitle.

    Uses uppercase small-caps style for visual hierarchy.
    """
    st.markdown(f"### {title}")
    if description:
        st.caption(description)


# ── Card Container ────────────────────────────────────────────


def card_container(title: str = "", *, key: str = "") -> st.container:
    """Return a styled container resembling a card.

    Usage:
        with card_container("Section Title"):
            st.write("content")
    """
    c = st.container(key=key)
    if title:
        with c:
            st.markdown(f"**{title}**")
    return c


# ── Confirm Dialog ────────────────────────────────────────────


def confirm_dialog(message: str, key: str) -> bool:
    """Simple confirmation button — returns True when clicked."""
    return st.button(message, key=key)


# ── Loading Placeholder ───────────────────────────────────────


def loading_skeleton(lines: int = 3) -> None:
    """Render a skeleton loading placeholder."""
    for _ in range(lines):
        st.markdown(
            '<div style="background:#1E293B;border-radius:6px;height:14px;'
            'margin:8px 0;animation:pulse 1.5s infinite;opacity:0.5;"></div>',
            unsafe_allow_html=True,
        )
