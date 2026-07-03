# 项目长期记忆

## 项目概况
- 名称：智能体自动化测试平台（探索性测试平台）
- 入口：`streamlit run src/ui/app.py` / `python run.py`
- 测试环境：https://app.example.com（示例平台平台）
- 技术栈：Python 3.13 + Streamlit + Playwright + Midscene（VL 视觉定位） + SQLite
- 测试套件：617 passed, 3 skipped

## 架构方向（2026-06-22 评审结论）
- 正在重设计为"AI 驱动的多端探索性测试平台"
- 核心设计：适配器模式（Web/Android/小程序三端统一接口）+ 两路用例生成（种子+探索发现）+ 经验沉淀（interaction_cache + interaction_patterns）
-   设计文档：`docs/superpowers/specs/2026-06-22-exploratory-testing-platform-redesign.md`
- 评审报告：
  - 首轮：`docs/superpowers/specs/2026-06-22-architecture-review.md`
  - 第二轮（v3 版）：`docs/superpowers/specs/2026-06-22-architecture-review-v2.md`
  - 第三轮/最终（v4 版）：`docs/superpowers/specs/2026-06-22-architecture-review-v3.md`
- Phase 1a 计划评审：`docs/superpowers/plans/2026-06-22-phase1a-core-restructuring-review.md`

## 关键风险与待办（2026-06-22 第三轮评审更新）
1. `_decide_next_action` 已改为两阶段决策模型（元素识别 → 从列表选择），ADR-003 完全解决
2. 探索任务异步化已拆分为 Phase 1a（核心重构 1.5 周）+ Phase 1b（异步化改造 1 周），ADR-004 完全解决
3. 小程序 DevTools Protocol 可行性：Phase 1.5 验证，风险可控
4. `page_signature` 算法已在设计文档中显式定义
5. Midscene Android SDK 真实性：Phase 1.5 验证，准备纯 adb+VL 降级方案，风险可控
6. `TestDataProvider` 和 `ExpectationComparator` 已加入 v4 设计
7. UI 重构已拆分为 Phase 5a（核心 4 页）+ Phase 5b（可视化+高级）
8. **Phase 1a 计划执行前需修正**：WebAdapter 复用 SessionManager/LoginManager、Windows ProactorEventLoop 修复、旧代码迁移策略、四个核心引擎文件最小骨架

## 实施状态
- 设计文档评级：A（可以进入 Phase 1a 实施阶段）
- Phase 1a 计划评级：B+（需修正 4 个关键问题后执行）

## 已知坑（勿重踩）
- Windows 上 sync_playwright 必须用 ProactorEventLoop
- Playwright networkidle 在示例平台 SPA 永远不触发，用 load + sleep(2500)
- 示例平台登录：dev 环境滑块登录，正式环境扫码登录（不同路由）
- HTTP 200 ≠ 认证通过，必须检查 JSON body 里的 ok/code 字段
- loguru 不支持 %s 占位符，用 f-string
- open() 必须指定 encoding="utf-8"
- SQLite 连接对象在 POKB 类里是 _conn 不是 _db
