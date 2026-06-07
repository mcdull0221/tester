"""Report center page — generate and download test plan & defect reports."""

import tempfile
import streamlit as st

from src.ui.components import section_header


def show():
    st.title("📄 报告中心")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    report_type = st.radio(
        "报告类型",
        ["📊 计划执行报告", "🐛 缺陷汇总报告"],
        horizontal=True,
    )

    st.divider()

    if report_type == "📊 计划执行报告":
        _render_plan_report(db_path)
    else:
        _render_defect_report(db_path)


def _render_plan_report(db_path: str):
    """Render plan report generator UI."""
    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    try:
        plans = store.list_all(limit=100)

        if not plans:
            st.info("暂无测试计划")
            return

        # Auto-detect plan from session state (coming from plan page)
        preselected = st.session_state.get("plan_for_report", "")

        plan_options = {
            f"{p.get('plan_name', '')} ({p.get('plan_id', '')})": p
            for p in plans
        }
        labels = list(plan_options.keys())

        default_idx = 0
        if preselected:
            for i, label in enumerate(labels):
                if preselected in label:
                    default_idx = i
                    break

        col1, col2 = st.columns([3, 1])
        with col1:
            selected_label = st.selectbox(
                "选择计划",
                labels,
                index=default_idx,
                key="report_plan_select",
            )
        with col2:
            format_choice = st.selectbox(
                "输出格式",
                ["HTML", "PDF"],
                key="report_format",
                help="PDF 需要 WeasyPrint 库支持",
            )

        if preselected:
            # Clear after use
            st.session_state["plan_for_report"] = ""

        if st.button("📊 生成报告", type="primary", use_container_width=True, key="gen_plan_report"):
            plan = plan_options[selected_label]
            plan_id = plan.get("plan_id", "")

            with st.spinner(f"生成报告: {plan.get('plan_name', '')}..."):
                try:
                    from src.reports.report_generator import ReportGenerator
                    generator = ReportGenerator(db_path=db_path)

                    fmt = format_choice.lower()
                    result = generator.generate_plan_report(plan_id, format=fmt)

                    if fmt == "html":
                        # Preview
                        with st.expander("📄 HTML 预览", expanded=True):
                            st.components.v1.html(result, height=800, scrolling=True)

                        # Download
                        st.download_button(
                            label="📥 下载 HTML 报告",
                            data=result,
                            file_name=f"plan_report_{plan_id}.html",
                            mime="text/html",
                            key="dl_plan_html",
                            use_container_width=True,
                        )
                    else:
                        # PDF — result is a file path
                        st.success(f"PDF 报告已生成: {result}")
                        try:
                            with open(result, "rb") as f:
                                pdf_data = f.read()
                            st.download_button(
                                label="📥 下载 PDF 报告",
                                data=pdf_data,
                                file_name=f"plan_report_{plan_id}.pdf",
                                mime="application/pdf",
                                key="dl_plan_pdf",
                                use_container_width=True,
                            )
                        except FileNotFoundError:
                            st.warning("PDF 文件未找到，可能 WeasyPrint 未安装。")
                            st.info("请安装 WeasyPrint: `pip install weasyprint`，或选择 HTML 格式。")

                except Exception as e:
                    st.error(f"生成失败: {e}")

    finally:
        store.close_connection()


def _render_defect_report(db_path: str):
    """Render defect report generator UI."""
    col1, col2 = st.columns([1, 3])
    with col1:
        days = st.selectbox(
            "统计天数",
            [1, 3, 7, 14, 30],
            index=2,
            key="defect_report_days",
            help="统计最近 N 天内的缺陷",
        )

    if st.button("🐛 生成缺陷报告", type="primary", use_container_width=True, key="gen_defect_report"):
        with st.spinner(f"生成最近 {days} 天缺陷报告..."):
            try:
                from src.reports.report_generator import ReportGenerator
                generator = ReportGenerator(db_path=db_path)

                html = generator.generate_defect_report(days=days)

                with st.expander("📄 报告预览", expanded=True):
                    st.components.v1.html(html, height=800, scrolling=True)

                st.download_button(
                    label="📥 下载缺陷报告",
                    data=html,
                    file_name=f"defect_report_{days}d.html",
                    mime="text/html",
                    key="dl_defect_html",
                    use_container_width=True,
                )

            except Exception as e:
                st.error(f"生成失败: {e}")
