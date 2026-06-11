# 智能体自动化测试平台 — Claude 工作指南

<!-- COMPACT-PRESERVE: 全部保留。本文件是项目工作指南，压缩时必须完整保留。 -->

## 项目速览

- **入口**: `streamlit run src/ui/app.py` (Web), `python run.py` (CLI)
- **测试**: `pytest tests/ -v --tb=short -q` (617 passed, 3 skipped)
- **数据库**: `data/platform.db` (SQLite)
- **Python**: 3.13+, `src/` 为源码, `scripts/` 为独立脚本
- **Streamlit 导航**: 自定义路由 (app.py page_map), 不要用 `pages/` 目录

---

## 🌐 示例平台平台测试

- **测试环境**: `https://app.example.com`
- **正式环境**: 需扫码登录，测试前先问我
- **登录流程**: `/#/auth/login` → 滑块验证 → ***REMOVED*** (已自动填入) → 点击登录
- **滑块**: `[name="captcha-action"]` 拖到轨道最右 → 出现"验证通过" → 再点登录
- **登录后**: 直接访问目标 hash 路由即可，无需重复登录（由 `LoginManager` 管理）
- **常用测试网点**: 鱼你在一起(算力小镇店)
- **常用设备编号**: HB123456
- **页面模块**: 工作台, 订单中心, 财务中心, 设备中心, 运营中心, 用户中心, 供应链

---

## 🚫 已踩过的坑（避免重复犯错）

### 1. Windows GBK 编码问题
```python
# ❌ 默认 open() 在中文 Windows 上走 GBK，中文乱码
with open("file.json") as f: data = json.load(f)

# ✅ 始终显式指定 UTF-8
with open("file.json", "r", encoding="utf-8") as f: data = json.load(f)
```
**影响**: json.load、csv、subprocess 输出全部可能乱码。

### 2. Bash 中不要写复杂 Python 一行流
```bash
# ❌ 在 python -c 中写 for/if/regex 带转义字符
python -c "for x in data: print(x['key'])"  # 语法错误或引号冲突

# ✅ 写临时 .py 脚本再执行
python C:/temp/script.py
```
**原因**: Shell 转义层 + Python 转义层 = 引用地狱。

### 3. 大型 JSON/XML 输出不要直接 Read
- `Read` 工具限制 ~25K tokens，超限直接拒绝
- MCP 返回的大 JSON（如 `get_meta_data`）会写入 `tool-results/` 目录
- **策略**: 写 Python 脚本解析 tool-result 文件 → 提取关键信息 → 输出小文件 → Read

### 4. 字段名拼写：先用 Grep 确认
```python
# ❌ 凭记忆写字段名
_attr(case, "precondition")   # 实际字段是 preconditions（有 s）

# ✅ 先 Grep 确认
# Grep: pattern="precondition" in case_model.py
```
**已知易错字段**: `preconditions` (not precondition), `module_path` (not module), `test_item` (not test_title)

### 5. Agent/Store 构造函数：先 Read 源码
```python
# ❌ 凭印象调用
agent = CaseGenerationAgent()  # 实际需要 case_store 参数
agent.generate(module="x", context_k=5)  # 参数名是 module_name, max_cases

# ✅ 先 Read 类定义，确认 __init__ 和主方法的签名
```

### 6. `_attr()` 辅助模式：统一使用
```python
# ✅ 兼容 dataclass 和 dict 的安全访问
def _attr(obj, name, default=""):
    if hasattr(obj, name): return getattr(obj, name, default)
    if isinstance(obj, dict): return obj.get(name, default)
    return default

# ❌ 不要混用 case.get("field") 和 case.field
# store.list_all() 返回 TestCase 对象（有 .field）, list(dict) 才有 .get()
```

### 7. Streamlit 限制
- `st.button()` 不能放在 `st.form()` 内部 → 按钮移到 form 外面
- `st.checkbox()` 不能用 `st.dataframe()` 的列渲染 → 改用 `st.multiselect()`
- Streamlit 自动发现 `pages/` 目录 → 已通过 `.streamlit/config.toml` 禁用

### 8. TianXuan SPA 登录 — 不要依赖 LoginManager 的自动滑块
```python
# ❌ LoginManager._drag_slider() 的滑块检测已失效（tianxuan 验证逻辑变更）
#    返回 is-passing=false, verified=False，永远无法自动通过
# ❌ 在 Bash 中用 input() 等待用户操作 → 非交互环境 get EOFError
#     print("按回车继续...") → input() → EOFError

# ✅ 打开可见浏览器，用 time.sleep() 倒计时给用户手动登录
page.goto(login_url)
print(">>> 请在浏览器中滑动滑块并登录，你有 20 秒...")
time.sleep(20)
# 检测 URL 变化确认登录成功
if "/auth/login" not in page.url:
    print("登录成功")
```
**影响**: 所有需要登录示例平台的自动化脚本。**不要相信 LoginManager 能自动过滑块**，也不要相信 input() 在非终端环境能工作。

### 9. Playwright `networkidle` 在示例平台 SPA 永远不触发
```python
# ❌ 示例平台是 Vue SPA，有持续的后台轮询（心跳/websocket）
#    networkidle 等待网络空闲，但轮询永不停止 → 必然超时
page.goto(url, wait_until="networkidle")  # 30秒后 TimeoutError

# ✅ 始终用 'load' + 固定等待
page.goto(url, wait_until="load", timeout=30000)
page.wait_for_timeout(2500)  # 等 SPA 渲染
```
**影响**: 任何对 TianXuan SPA 的 `page.goto()` 调用。

### 10. 爬取 SPA 前必须确认登录态有效 — JWT 缓存 ≠ 有效
```python
# ❌ 上次的 auth_state.json 看起来有 8KB，实际 token 可能已过期
#    过期 token → 导航到大屏/数据页 → 只显示外层壳（10 个元素）
#    但不会触发 401，因为 SPA 静默处理了
context = browser.new_context(storage_state=old_auth_state)

# ✅ 每次启动先导航到登录页验证
page.goto(login_url)
if "/auth/login" not in page.url:
    print("登录态有效，跳过登录")
else:
    # 等待用户手动登录
```
**后果**: 6/16 页面元素少于 15 个，上次全量爬取的 auth token 实际已过期，只拿到了页面外壳。

### 11. POKB 删除旧记录要用 `pokb._conn`（不是 `_db`）
```python
# ❌ POKB 类没有 _db 属性
pokb._db.execute("DELETE FROM page_objects WHERE ...")

# ✅ 连接对象是 _conn
pokb._conn.execute("DELETE FROM page_objects WHERE page_url=? AND source IN (?,?)",
                   [url, 'api_crawl', 'api_crawl_dialog'])
pokb._conn.commit()
```
**原因**: PageObjectKB 内部用 `self._conn = sqlite3.connect(...)`，没有 `self._db`。

### 12. Playwright 后台进程残留会阻塞后续启动
```python
# ❌ 上次运行异常退出，chromium.exe 进程残留
#    下次 launch() 时可能卡住（端口冲突或 profile lock）

# ✅ 每次启动前清理残留进程
# taskkill /F /IM chromium.exe 2>nul
```
**表现**: 脚本卡在第一行不输出任何日志，`tasklist` 看不到新进程但旧 chromium 残留。

### 13. Windows 上 Playwright 必须用 ProactorEventLoop
```python
# ❌ Streamlit/默认 Python 使用 SelectorEventLoop，不支持 subprocess
#    sync_playwright().start() → NotImplementedError
#    错误: "Future exception was never retrieved ... NotImplementedError"

# ✅ 在 sync_playwright().start() 之前设置
import sys, asyncio
if sys.platform == 'win32':
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
```
**影响**: 任何调用 `sync_playwright().start()` 的代码，包括 `SessionManager.start()` 和 runner 的独立模式。`execution_scheduler.py` 已内置此修复，但 `session_manager.py` 一开始漏了。

### 14. TianXuan API probe 必须检查 JSON body（HTTP 200 ≠ 认证通过）
```python
# ❌ 只检查 HTTP 状态码 — 示例平台认证失败时也返回 200
resp = urlopen(req, timeout=10)
if resp.status == 200:
    return True  # 假阳性！token 实际已过期

# ✅ HTTP 200 后还要解析 JSON body
body = json.loads(resp.read())
if body.get('ok') == 0 or str(body.get('code', '')) == '401':
    return False  # 真正的认证失败: {"ok":0,"code":"401","msg":"未授权，不能服务"}
return True
```
**影响**: 所有 `is_authenticated()` 调用。之前 probe 永远返回 True（HTTP 200），导致 SessionManager 认为 token 有效跳过登录，执行时导航到目标页发现实际已过期，只拿到页面外壳。

### 15. 示例平台正式环境登录页是扫码（不是滑块+密码）
```python
# ❌ 硬编码 /#/auth/login — 正式环境是 /#/auth/qrcode-login
login_url = self._resolve_url('/#/auth/login')

# ✅ URL 含 "dev" → 滑块登录，否则 → 扫码登录
def _get_login_path(self):
    return '/#/auth/login' if 'dev' in self.base_url else '/#/auth/qrcode-login'
```
**影响**: `ensure_authenticated_headed()` 和 `_login_tianxuan()` 两个方法。正式环境打开滑块登录页可能 404 或行为不一致。同时正式环境的退出检测也要检查 `/auth/qrcode-login` 而非仅 `/auth/login`。

### 16. loguru 不支持 %s 格式占位符
```python
# ❌ loguru 的 logger.info() 不做 %s 插值
logger.info("[midscene] case=%s mode=%s", case_id, mode)

# ✅ 用 f-string
logger.info(f"[midscene] case={case_id} mode={mode}")
```
**影响**: 所有 `logger.info/debug/warning` 调用。loguru 的日志格式与 Python 标准 logging 不同，`%s` 占位符不会被替换。

---

## 📁 关键文件索引

| 文件 | 用途 |
|------|------|
| `src/ui/app.py` | Web 入口 + 导航路由 |
| `src/ui/components.py` | 全局 CSS + KPI/状态/卡片组件 |
| `src/ui/util.py` | `safe_store_call()`, `render_case_detail()` |
| `src/storage/case_model.py` | TestCase + TestStep 数据类 |
| `src/storage/case_store.py` | SQLite CRUD + `export_to_excel()` |
| `src/agents/case_generator.py` | `CaseGenerationAgent(case_store=)` → `generate(module_name=, max_cases=)` |
| `src/formatters/` | 步骤格式化 + 字段映射 |
| `scripts/import_xmind_cases.py` | XMind 导入 (支持 7 条规范 + `--structure` 旧模式) |
| `scripts/export_xmind_cases.py` | XMind 导出 |
| `scripts/import_excel_cases.py` | Excel 导入 (模板 10 列 + 旧格式兼容) |
| `.streamlit/config.toml` | Streamlit 配置 (dark theme + 禁用原生 multipage) |

---

## 🛠️ Skills

| Skill | 用途 | 触发场景 |
|-------|------|---------|
| `.claude/skills/midscene-debug.md` | Midscene 执行调试排查 | 执行失败、超时、0 步骤 |
| `.claude/skills/prototype-to-cases.md` | 原型→测试用例生成 | 有新需求要设计用例 |
| `.claude/skills/db-schema-change.md` | 数据库 schema 变更模板 | 需要给表加字段 |

---

## 🔧 常见操作

```bash
# 运行 Web
streamlit run src/ui/app.py

# 运行测试
pytest tests/ -v --tb=short -q

# 导入 XMind (规范模式)
python scripts/import_xmind_cases.py -i input.xmind

# 导入 XMind (旧层级映射)
python scripts/import_xmind_cases.py -i input.xmind --structure "1=module,2=sub_function,3=test_item,4+=steps"

# 导出 XMind
python scripts/export_xmind_cases.py -o output.xmind

# 导入 Excel
python scripts/import_excel_cases.py -i input.xlsx
```

---

## 🔌 MCP 配置

项目配置了两个 MCP 服务器，用于原型读取和生成：

### modao-proto-mcp（墨刀 — 原型生成器）

| 项目 | 说明 |
|------|------|
| **用途** | 从文本描述生成 HTML 原型（`gen_html`）、生成设计说明（`gen_description`）、导入到墨刀空间（`import_html`） |
| **认证** | API Token: `d9749efb5445419db50be5381bf87e46` |
| **域名** | `https://modao.cc` |
| **能力** | ⚠️ **仅生成，不能读取已有原型**。共 3 个工具，全部是生成类 |
| **配置** | `~/.claude.json` → `modao-proto-mcp` |

### Calicat MCP（Calicat — 原型读取器）

| 项目 | 说明 |
|------|------|
| **用途** | 读取 Calicat 原型：`get_meta_data`（骨架）、`get_design_data`（样式）、`get_interaction_design_data`（交互）、`get_screenshots`（截图） |
| **认证** | 浏览器 OAuth 2.0（无静态 Token） |
| **域名** | `https://www.calicat.cn` |
| **能力** | 仅读取 Calicat 自己的原型，不能读墨刀 |
| **配置** | `~/.claude.json` → `mcpServers` |

### ⚠️ 重要区别

- **墨刀 (modao.cc)** 和 **Calicat (calicat.cn)** 是 **两个完全不同的产品**，域名不同、MCP 不同、互不通用
- **modao-proto-mcp** — 只能生成新原型，不能读已有原型
- **Calicat MCP** — 只能读 Calicat 自己的原型，不能读墨刀
- **读取墨刀原型** — 唯一方式是浏览器自动化（Playwright 或 Chrome MCP）

### ❌ 已踩坑：墨刀链接读取方式

| 方式 | 结果 | 原因 |
|------|------|------|
| `httpx.get(modao.cc/proto/...)` | ❌ 返回 2.9KB SPA 壳 | 原型是 JS 动态渲染的单页应用 |
| modao API (`/api/v1/proto/` 等) | ❌ 全部 404 | modao 没有公开 REST API |
| modao-proto-mcp | ❌ 不能读 | 只有 3 个生成工具（gen_html/gen_description/import_html） |
| Calicat MCP (`get_meta_data`) | ⚠️ 能定位但无权读 | OAuth 未授权 |
| **Chrome MCP / 浏览器渲染** | ✅ 唯一可行方式 | 通过 `opencli browser` 或 Chrome MCP 打开链接获取渲染后内容 |

> **结论：读取 modao.cc 原型内容的唯一方式是浏览器自动化。** 别再尝试 API 或 MCP 直接读取。

### ✅ Calicat MCP 已验证（仅限 Calicat 自己的原型）

| 测试文件 | URL | 结果 |
|----------|-----|------|
| 智能售卖数据管理系统 | `calicat.cn/design/2051914164513374208` | ✅ 完整读取（3 页面、546 frames、含样式和截图） |

> ⚠️ Calicat MCP 不能读取墨刀(modao.cc)的原型。两个平台完全独立。

### 🐛 MCP 配置踩坑：cmd /c 包装

```json
// ❌ 错误：cmd /c 包装会破坏 MCP 通信
{ "command": "cmd", "args": ["/c", "npx", "-y", "mcp-remote@latest", "..."] }

// ✅ 正确：直接用 npx
{ "command": "npx", "args": ["-y", "mcp-remote@latest", "..."] }
```

### OAuth 授权流程

```bash
# 在终端运行，会打开浏览器要求登录 calicat.cn 并授权
npx -y mcp-remote@latest https://www.calicat.cn/mcp
```

---

## 📋 跨对话恢复

当前进度记录在 `.claude/progress.md`。新对话或 `/clear` 后：

```
.read .claude/progress.md
```

然后说"继续上次的进度"即可无缝续上。

<!-- superpowers-zh:begin (do not edit between these markers) -->
# Superpowers-ZH 中文增强版

本项目已安装 superpowers-zh 技能框架（20 个 skills）。

## 核心规则

1. **收到任务时，先检查是否有匹配的 skill** — 哪怕只有 1% 的可能性也要检查
2. **设计先于编码** — 收到功能需求时，先用 brainstorming skill 做需求分析
3. **测试先于实现** — 写代码前先写测试（TDD）
4. **验证先于完成** — 声称完成前必须运行验证命令

## 可用 Skills

Skills 位于 `.claude/skills/` 目录，每个 skill 有独立的 `SKILL.md` 文件。

- **brainstorming**: 在任何创造性工作之前必须使用此技能——创建功能、构建组件、添加功能或修改行为。在实现之前先探索用户意图、需求和设计。
- **chinese-code-review**: 中文 review 沟通参考——话术模板、分级标注（必须修复/建议修改/仅供参考）、国内团队常见反模式应对。仅在用户显式 /chinese-code-review 时调用，不要根据上下文自动触发。
- **chinese-commit-conventions**: 中文 commit 与 changelog 配置参考——Conventional Commits 中文适配、commitlint/husky/commitizen 中文模板、conventional-changelog 中文配置。仅在用户显式 /chinese-commit-conventions 时调用，不要根据上下文自动触发。
- **chinese-documentation**: 中文文档排版参考——中英文空格、全半角标点、术语保留、链接格式、中文文案排版指北约定。仅在用户显式 /chinese-documentation 时调用，不要根据上下文自动触发。
- **chinese-git-workflow**: 国内 Git 平台配置参考——Gitee、Coding.net、极狐 GitLab、CNB 的 SSH/HTTPS/凭据/CI 接入差异与镜像同步配置。仅在用户显式 /chinese-git-workflow 时调用，不要根据上下文自动触发。
- **dispatching-parallel-agents**: 当面对 2 个以上可以独立进行、无共享状态或顺序依赖的任务时使用
- **executing-plans**: 当你有一份书面实现计划需要在单独的会话中执行，并设有审查检查点时使用
- **finishing-a-development-branch**: 当实现完成、所有测试通过、需要决定如何集成工作时使用——通过提供合并、PR 或清理等结构化选项来引导开发工作的收尾
- **mcp-builder**: MCP 服务器构建方法论 — 系统化构建生产级 MCP 工具，让 AI 助手连接外部能力
- **receiving-code-review**: 收到代码审查反馈后、实施建议之前使用，尤其当反馈不明确或技术上有疑问时——需要技术严谨性和验证，而非敷衍附和或盲目执行
- **requesting-code-review**: 完成任务、实现重要功能或合并前使用，用于验证工作成果是否符合要求
- **subagent-driven-development**: 当在当前会话中执行包含独立任务的实现计划时使用
- **systematic-debugging**: 遇到任何 bug、测试失败或异常行为时使用，在提出修复方案之前执行
- **test-driven-development**: 在实现任何功能或修复 bug 时使用，在编写实现代码之前
- **using-git-worktrees**: 当需要开始与当前工作区隔离的功能开发，或在执行实现计划之前使用——通过原生工具或 git worktree 回退机制确保隔离工作区存在
- **using-superpowers**: 在开始任何对话时使用——确立如何查找和使用技能，要求在任何响应（包括澄清性问题）之前调用 Skill 工具
- **verification-before-completion**: 在宣称工作完成、已修复或测试通过之前使用，在提交或创建 PR 之前——必须运行验证命令并确认输出后才能声称成功；始终用证据支撑断言
- **workflow-runner**: 在 Claude Code / OpenClaw / Cursor 中直接运行 agency-orchestrator YAML 工作流——无需 API key，使用当前会话的 LLM 作为执行引擎。当用户提供 .yaml 工作流文件或要求多角色协作完成任务时触发。
- **writing-plans**: 当你有规格说明或需求用于多步骤任务时使用，在动手写代码之前
- **writing-skills**: 当创建新技能、编辑现有技能或在部署前验证技能是否有效时使用

## 如何使用

当任务匹配某个 skill 时，使用 `Skill` 工具加载对应 skill 并严格遵循其流程。绝不要用 Read 工具读取 SKILL.md 文件。

如果你认为哪怕只有 1% 的可能性某个 skill 适用于你正在做的事情，你必须调用该 skill 检查。
<!-- superpowers-zh:end -->
