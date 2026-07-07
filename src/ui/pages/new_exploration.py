"""New Exploration page — create and launch an AI exploration session."""
from __future__ import annotations

import streamlit as st
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    st.title("🔬 新建探索")
    st.caption("配置并启动一次 AI 驱动的探索性测试")

    _show_exploration_form()


# ══════════════════════════════════════════════════════════════
# Main Form
# ══════════════════════════════════════════════════════════════

def _show_exploration_form():
    # ── Step 1: Platform ──
    st.markdown("**Step 1 · 选择平台**")
    platform = st.radio(
        "目标平台",
        ["Web", "Android", "微信小程序", "支付宝小程序", "鸿蒙"],
        horizontal=True,
        label_visibility="collapsed",
    )

    # ── Step 2: Platform-specific config ──
    st.markdown("**Step 2 · 平台配置**")
    target, extra_config = _platform_config(platform)

    # ── Step 3: Exploration Mode ──
    st.markdown("**Step 3 · 探索模式**")
    mode = st.radio(
        "探索模式",
        ["🎯 单次探索", "🚀 全自动探索"],
        horizontal=True,
        help="单次探索：执行一次探索\n全自动探索：自动执行多个阶段，输出完整报告",
    )

    if mode == "🎯 单次探索":
        _show_single_exploration_config()
    else:
        _show_full_auto_config()

    # ── Step 4: Requirement Source ──
    st.markdown("**Step 4 · 需求来源（可选）**")
    req_source = st.selectbox(
        "需求来源",
        ["无", "文档", "Figma", "Calicat", "Stitch"],
        help="选择需求来源以获得更有针对性的探索",
        label_visibility="collapsed",
    )
    text_content, mcp_url = _requirement_source(req_source)

    st.divider()

    # ── Start Button ──
    if mode == "🎯 单次探索":
        if st.button("🚀 开始探索", type="primary", use_container_width=True):
            if not target:
                st.error("请输入目标地址")
                return
            _start_single_exploration(platform, target, extra_config)
    else:
        if st.button("🚀 开始全自动探索", type="primary", use_container_width=True):
            if not target:
                st.error("请输入目标地址")
                return
            _start_full_auto_exploration(platform, target, extra_config)


# ══════════════════════════════════════════════════════════════
# Single Exploration Config
# ══════════════════════════════════════════════════════════════

def _show_single_exploration_config():
    st.markdown("**探索配置**")
    col1, col2 = st.columns(2)
    with col1:
        strategy = st.selectbox(
            "探索策略",
            ["broad", "deep", "boundary", "guided"],
            index=0,
            format_func=lambda s: {
                "broad": "🌐 广度优先 — 覆盖更多页面",
                "deep": "🔍 深度优先 — 深入单个功能",
                "boundary": "🚧 边界测试 — 异常输入测试",
                "guided": "📋 需求引导 — 按需求文档测试",
            }[s],
        )
    with col2:
        max_steps = st.number_input("最大步数", min_value=10, max_value=500, value=100, step=10)

    st.markdown("**运行模式**")
    visual_mode = st.radio(
        "运行模式",
        ["👁️ 可视化模式", "⚡ 后台模式"],
        horizontal=True,
    )

    st.markdown("**登录凭证（可选）**")
    col_user, col_pass = st.columns(2)
    with col_user:
        login_username = st.text_input("用户名", placeholder="留空则不自动登录", key="login_user")
    with col_pass:
        login_password = st.text_input("密码", type="password", placeholder="留空则不自动登录", key="login_pass")

    st.session_state["exp_config"] = {
        "strategy": strategy,
        "max_steps": max_steps,
        "show_browser": visual_mode == "👁️ 可视化模式",
        "username": login_username,
        "password": login_password,
    }


# ══════════════════════════════════════════════════════════════
# Full Auto Exploration Config
# ══════════════════════════════════════════════════════════════

def _show_full_auto_config():
    st.info("🚀 **全自动探索模式**：自动执行多个阶段，输出完整测试报告")

    st.markdown("**探索阶段配置**")

    col1, col2 = st.columns(2)
    with col1:
        phase1_steps = st.number_input("阶段1: 结构发现（步数）", min_value=50, max_value=500, value=200, step=50,
                                        help="广度优先，发现所有页面和导航")
        phase2_steps = st.number_input("阶段2: 功能覆盖（步数）", min_value=50, max_value=500, value=300, step=50,
                                        help="深度优先，覆盖所有功能")
    with col2:
        phase3_steps = st.number_input("阶段3: 边界测试（步数）", min_value=50, max_value=500, value=100, step=50,
                                        help="边界测试，发现异常问题")
        show_browser = st.checkbox("可视化模式", value=False,
                                   help="实时显示探索过程（较慢）")

    st.markdown("**登录凭证（可选）**")
    col_user, col_pass = st.columns(2)
    with col_user:
        login_username = st.text_input("用户名", placeholder="留空则不自动登录", key="auto_login_user")
    with col_pass:
        login_password = st.text_input("密码", type="password", placeholder="留空则不自动登录", key="auto_login_pass")

    st.session_state["exp_config"] = {
        "mode": "full_auto",
        "phase1_steps": phase1_steps,
        "phase2_steps": phase2_steps,
        "phase3_steps": phase3_steps,
        "show_browser": show_browser,
        "username": login_username,
        "password": login_password,
    }


# ══════════════════════════════════════════════════════════════
# Platform-specific Config
# ══════════════════════════════════════════════════════════════

def _platform_config(platform: str) -> tuple[str, dict]:
    extra_config = {}

    if platform == "Web":
        target = st.text_input("目标 URL", value="https://app.example.com",
                               placeholder="https://example.com")
        return target, extra_config

    elif platform == "Android":
        col1, col2 = st.columns(2)
        with col1:
            device_id = st.text_input("设备 ID", value="auto", placeholder="auto 或具体设备ID")
        with col2:
            app_package = st.text_input("App 包名", placeholder="com.example.app")
        extra_config["device_id"] = device_id
        extra_config["app_package"] = app_package
        return device_id, extra_config

    elif platform == "微信小程序":
        col1, col2 = st.columns(2)
        with col1:
            device_id = st.text_input("设备 ID", value="auto", placeholder="auto 或具体设备ID")
        with col2:
            app_id = st.text_input("小程序 AppID", placeholder="wx1234567890abcdef")
        extra_config["device_id"] = device_id
        extra_config["mp_platform"] = "wechat"
        return app_id, extra_config

    elif platform == "支付宝小程序":
        col1, col2 = st.columns(2)
        with col1:
            device_id = st.text_input("设备 ID", value="auto", placeholder="auto 或具体设备ID")
        with col2:
            app_id = st.text_input("小程序 AppID", placeholder="2021001100000000")
        extra_config["device_id"] = device_id
        extra_config["mp_platform"] = "alipay"
        return app_id, extra_config

    elif platform == "鸿蒙":
        col1, col2 = st.columns(2)
        with col1:
            device_id = st.text_input("设备 ID", value="auto", placeholder="auto 或具体设备ID")
        with col2:
            app_package = st.text_input("App 包名", placeholder="com.example.app")
        bundle_id = st.text_input("Bundle ID", placeholder="com.example.app")
        extra_config["device_id"] = device_id
        extra_config["app_package"] = app_package
        extra_config["bundle_id"] = bundle_id
        return device_id, extra_config

    return "", extra_config


# ══════════════════════════════════════════════════════════════
# Requirement Source
# ══════════════════════════════════════════════════════════════

def _requirement_source(source: str) -> tuple[str | None, str | None]:
    if source == "无":
        return None, None
    elif source == "文档":
        uploaded = st.file_uploader("上传需求文档", type=["txt", "md", "html"])
        if uploaded:
            text = uploaded.read().decode("utf-8", errors="replace")
            st.success(f"已上传: {uploaded.name} ({len(text)} 字符)")
            return text, None
        return None, None
    elif source == "Figma":
        url = st.text_input("Figma 文件 URL", placeholder="https://www.figma.com/file/...")
        return None, url if url else None
    elif source == "Calicat":
        url = st.text_input("Calicat 设计稿 URL", placeholder="https://www.calicat.cn/design/...")
        return None, url if url else None
    elif source == "Stitch":
        stitch_input = st.text_area("Stitch 导出内容", placeholder="粘贴 Stitch 导出的项目信息", height=150)
        return None, stitch_input if stitch_input else None
    return None, None


# ══════════════════════════════════════════════════════════════
# Single Exploration
# ══════════════════════════════════════════════════════════════

def _start_single_exploration(platform: str, target: str, extra_config: dict):
    config = st.session_state.get("exp_config", {})
    strategy = config.get("strategy", "broad")
    max_steps = config.get("max_steps", 100)
    show_browser = config.get("show_browser", False)
    username = config.get("username", "")
    password = config.get("password", "")

    if show_browser and platform == "Web":
        _run_visual_exploration(target, strategy, max_steps, headless=False,
                                platform=platform, username=username, password=password)
    else:
        _run_background_exploration(platform, target, extra_config, strategy, max_steps)


# ══════════════════════════════════════════════════════════════
# Full Auto Exploration
# ══════════════════════════════════════════════════════════════

def _start_full_auto_exploration(platform: str, target: str, extra_config: dict):
    config = st.session_state.get("exp_config", {})
    phase1_steps = config.get("phase1_steps", 200)
    phase2_steps = config.get("phase2_steps", 300)
    phase3_steps = config.get("phase3_steps", 100)
    show_browser = config.get("show_browser", False)
    username = config.get("username", "")
    password = config.get("password", "")

    st.subheader("🚀 全自动探索进行中...")

    # Overall progress
    total_steps = phase1_steps + phase2_steps + phase3_steps
    overall_progress = st.progress(0)
    phase_status = st.empty()

    results = {
        "phase1": {"pages": 0, "cases": 0, "gaps": 0},
        "phase2": {"pages": 0, "cases": 0, "gaps": 0},
        "phase3": {"pages": 0, "cases": 0, "gaps": 0},
    }
    
    # 共享的经验数据
    shared_experience = {
        "visited_urls": set(),
        "visited_texts": set(),
        "discovered_pages": {},
        "generated_cases": [],
    }

    # Phase 1: Structure Discovery
    phase_status.info("📋 **阶段 1/3: 结构发现** — 广度优先探索，发现所有页面")
    phase1_result = _run_exploration_phase(
        target, "broad", phase1_steps,
        f"阶段 1: 结构发现 ({phase1_steps} 步)",
        username=username, password=password, headless=not show_browser,
        shared_experience=shared_experience,
    )
    results["phase1"] = phase1_result
    overall_progress.progress(phase1_steps / total_steps)
    
    # 阶段间经验传递
    shared_experience["visited_urls"].update(phase1_result.get("visited_urls", set()))
    shared_experience["visited_texts"].update(phase1_result.get("visited_texts", set()))
    shared_experience["discovered_pages"].update(phase1_result.get("discovered_pages", {}))
    shared_experience["generated_cases"].extend(phase1_result.get("generated_cases", []))

    # Phase 2: Feature Coverage
    phase_status.info("🔍 **阶段 2/3: 功能覆盖** — 深度优先，覆盖所有功能")
    phase2_result = _run_exploration_phase(
        target, "deep", phase2_steps,
        f"阶段 2: 功能覆盖 ({phase2_steps} 步)",
        username=username, password=password, headless=not show_browser,
        shared_experience=shared_experience,
    )
    results["phase2"] = phase2_result
    overall_progress.progress((phase1_steps + phase2_steps) / total_steps)

    # Phase 3: Boundary Testing
    phase_status.info("🚧 **阶段 3/3: 边界测试** — 测试异常输入和边界条件")
    phase3_result = _run_exploration_phase(
        target, "boundary", phase3_steps,
        f"阶段 3: 边界测试 ({phase3_steps} 步)",
        username=username, password=password, headless=not show_browser,
        shared_experience=shared_experience,
    )
    results["phase3"] = phase3_result
    overall_progress.progress(1.0)

    # Generate report
    phase_status.success("✅ 全自动探索完成！")
    _generate_report(results, target)


def _run_exploration_phase(target: str, strategy: str, max_steps: int, phase_name: str,
                           username: str = "", password: str = "", headless: bool = True,
                           shared_experience: dict = None) -> dict:
    """Run a single exploration phase with experience sharing."""
    from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions
    from src.adapters.midscene_web_adapter import MidsceneWebAdapter
    from src.storage.knowledge_graph_store import KnowledgeGraphStore

    agent = ExplorerAgent()
    agent._stop = StopConditions(max_steps=max_steps)
    
    # 传递共享经验
    if shared_experience:
        agent._visited_urls = shared_experience.get("visited_urls", set())
        agent._visited_texts = shared_experience.get("visited_texts", set())
        agent._discovered_pages = shared_experience.get("discovered_pages", {})
        agent._all_generated_cases = shared_experience.get("generated_cases", [])

    adapter = MidsceneWebAdapter()
    agent.connect(adapter, target, headless=headless, username=username, password=password)

    results = agent.explore(target, strategy=strategy)

    # Save results to database
    try:
        store = KnowledgeGraphStore()
        exp_id = store.create_exploration(
            target=target,
            platform="web",
            strategy=strategy,
        )
        store.update_exploration_status(
            exp_id,
            status="completed",
            step_count=results["steps_taken"],
            pages_explored=len(results.get("pages_explored", [])),
            cases_generated=len(results.get("cases_generated", [])),
            gaps_found=len(results.get("gaps_found", [])),
        )
        store.close()
    except Exception:
        pass

    adapter.disconnect()

    return {
        "steps": results["steps_taken"],
        "pages": len(results.get("pages_explored", [])),
        "cases": len(results.get("cases_generated", [])),
        "gaps": len(results.get("gaps_found", [])),
        "steps_data": results.get("steps", []),
        # 返回共享经验数据
        "visited_urls": agent._visited_urls if hasattr(agent, '_visited_urls') else set(),
        "visited_texts": agent._visited_texts if hasattr(agent, '_visited_texts') else set(),
        "discovered_pages": agent._discovered_pages if hasattr(agent, '_discovered_pages') else {},
        "generated_cases": agent._all_generated_cases if hasattr(agent, '_all_generated_cases') else [],
    }


def _generate_report(results: dict, target: str):
    """Generate exploration report."""
    st.divider()
    st.subheader("📊 探索报告")

    # Summary
    total_steps = sum(r["steps"] for r in results.values())
    total_cases = sum(r["cases"] for r in results.values())
    total_gaps = sum(r["gaps"] for r in results.values())

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("总步数", total_steps)
    col2.metric("生成用例", total_cases)
    col3.metric("发现缺陷", total_gaps)
    col4.metric("探索阶段", "3/3")

    st.divider()

    # Phase details
    st.markdown("### 各阶段详情")

    for phase_name, phase_data in [("结构发现", results["phase1"]),
                                     ("功能覆盖", results["phase2"]),
                                     ("边界测试", results["phase3"])]:
        with st.expander(f"📋 {phase_name}"):
            col1, col2, col3 = st.columns(3)
            col1.metric("执行步数", phase_data["steps"])
            col2.metric("生成用例", phase_data["cases"])
            col3.metric("发现缺陷", phase_data["gaps"])

    # Recommendations
    st.divider()
    st.markdown("### 💡 建议")
    if total_gaps > 0:
        st.warning(f"发现 {total_gaps} 个潜在缺陷，建议逐一排查")
    if total_cases > 0:
        st.info(f"已生成 {total_cases} 个测试用例，可在「测试用例」页面查看")
    st.info("探索结果已保存，可在「探索地图」页面查看详细信息")


# ══════════════════════════════════════════════════════════════
# Background Exploration
# ══════════════════════════════════════════════════════════════

def _run_background_exploration(platform: str, target: str, extra_config: dict,
                                 strategy: str, max_steps: int):
    from src.core.explorer.process_manager import ProcessManager

    db_path = str(PROJECT_ROOT / "data" / "knowledge_graph.db")
    manager = ProcessManager(db_path=db_path)

    platform_map = {
        "Web": "web", "Android": "android",
        "微信小程序": "miniprogram", "支付宝小程序": "miniprogram",
        "鸿蒙": "harmony",
    }
    platform_lower = platform_map.get(platform, "web")

    with st.status("🚀 启动探索...", expanded=True) as status:
        st.write(f"**平台**: {platform}")
        st.write(f"**目标**: {target}")
        st.write(f"**策略**: {strategy}")
        st.write(f"**最大步数**: {max_steps}")

        try:
            exp_id = manager.start(target=target, platform=platform_lower,
                                   strategy=strategy, max_steps=max_steps)
            st.write(f"**探索 ID**: #{exp_id}")
            status.update(label=f"✅ 探索已启动 (ID: #{exp_id})", state="complete")
        except Exception as e:
            status.update(label="❌ 启动失败", state="error")
            st.error(f"启动失败: {e}")
            return

    st.info("探索在后台运行中。请前往「执行历史」页面查看进度。")
    manager.cleanup()


# ══════════════════════════════════════════════════════════════
# Visual Exploration
# ══════════════════════════════════════════════════════════════

def _run_visual_exploration(target: str, strategy: str, max_steps: int, headless: bool = True,
                            platform: str = "web", username: str = "", password: str = ""):
    st.subheader("🔍 探索进行中...")

    progress_bar = st.progress(0)
    status_text = st.empty()
    step_log = st.empty()
    screenshot_placeholder = st.empty()

    try:
        from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions
        from src.adapters.midscene_web_adapter import MidsceneWebAdapter

        status_text.info("正在连接浏览器 (MidsceneBridge)...")
        agent = ExplorerAgent()
        agent._stop = StopConditions(max_steps=max_steps)

        adapter = MidsceneWebAdapter()
        agent.connect(adapter, target, headless=headless, username=username, password=password)
        status_text.success("✅ 浏览器已连接")

        def _on_step(step_data, results):
            """Callback: update Streamlit UI after each step."""
            step = step_data.get("step", 0)
            progress_bar.progress(min(step / max_steps, 1.0))
            status_text.info(f"🔄 步骤 {step}/{max_steps}")
            url = step_data.get("page_url", "")[:60]
            page_type = step_data.get("page_type", "?")
            action = step_data.get("action", "")
            success = "✅" if step_data.get("success") else "❌"
            step_log.write(f"**步骤 {step}**: {success} {action} | {page_type} | {url}")
            screenshot_path = step_data.get("screenshot_path", "")
            if screenshot_path:
                try:
                    from pathlib import Path
                    img = Path(screenshot_path).read_bytes()
                    screenshot_placeholder.image(img, caption=f"步骤 {step}", width=600)
                except Exception:
                    pass

        results = agent.explore(target, strategy=strategy, platform=platform, on_step=_on_step)

        progress_bar.progress(1.0)
        total = results.get("steps_taken", 0)
        cases = len(results.get("cases_generated", []))
        gaps = len(results.get("gaps_found", []))
        status_text.success(
            f"✅ 探索完成！{total} 步 | {cases} 用例 | {gaps} 缺陷"
        )

    except Exception as e:
        status_text.error(f"❌ 探索失败: {e}")
        import traceback
        st.code(traceback.format_exc())
