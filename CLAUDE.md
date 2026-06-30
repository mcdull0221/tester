# 智能体探索性测试平台 — Claude 工作指南

<!-- COMPACT-PRESERVE: 全部保留。本文件是项目工作指南，压缩时必须完整保留。 -->

## 项目速览

- **入口**: `streamlit run src/ui/app.py` (Web), `python run.py` (CLI)
- **测试**: `pytest tests/unit/ -v --tb=short -q` (核心测试)
- **数据库**: `data/knowledge_graph.db` (SQLite)
- **Python**: 3.13+, `src/` 为源码, `scripts/` 为独立脚本
- **Streamlit 导航**: 自定义路由 (app.py page_map), 不要用 `pages/` 目录

---

## 🎯 平台定位

AI 驱动的多端探索性测试平台 — 给它一个目标（URL/APP/小程序），它自主探索、发现问题、生成用例。

### 核心能力

- **三端支持**: Web (Playwright) + Android (adb + Midscene) + 小程序 (adb + VL)
- **AI 驱动**: VL 视觉模型自动分析页面、决策下一步操作
- **需求驱动**: 支持从文档/Figma/Calicat 导入需求，带着需求探索
- **知识沉淀**: 操作经验缓存 + 组件策略库，越用越聪明
- **异步执行**: 探索任务在子进程运行，UI 不卡顿

---

## 🏗️ 架构设计

### 核心模块

```
src/
├── core/explorer/           # 探索引擎
│   ├── explorer_agent.py    # 探索智能体（两阶段决策）
│   ├── vision_explorer.py   # VL 视觉分析
│   ├── process_manager.py   # 子进程管理
│   └── explorer_status.py   # 状态跟踪
├── adapters/                # 平台适配器
│   ├── base_adapter.py      # 适配器基类
│   ├── web_adapter.py       # Web (Playwright)
│   ├── android_adapter.py   # Android (adb + Midscene)
│   └── miniprogram_adapter.py # 小程序 (adb + VL)
├── ai/                      # AI 层
│   ├── llm_client.py        # LLM 客户端
│   └── vl_client.py         # VL 视觉模型客户端
└── storage/                 # 数据存储
    └── knowledge_graph_store.py
```

### 探索流程

```
ExplorerAgent.explore(target, requirements)
  → adapter.connect(target)
  → loop:
      screenshot → VL 分析(结构化标签) → 决策(从元素列表选择) → 执行
      → 知识库记录页面节点 + 导航边
      → TestDesigner 实时生成用例
  → 停止条件触发 → 生成探索报告
```

### 停止策略

```python
StopConditions:
  coverage_stop: True      # 需求功能点全部覆盖
  saturation_steps: 10     # 连续 10 步无新发现
  max_steps: 100           # 最大步数
  max_tokens: 500000       # 最大 token
  max_wall_clock_sec: 1800 # 最大耗时 30 分钟
```

---

## 🔌 配置

### VL 模型配置

```bash
# .env.vl
VL_API_BASE=https://ark.cn-beijing.volces.com/api/coding/v1
VL_API_KEY=your-api-key
VL_MODEL_NAME=doubao-seed-2.0-code
```

### Android 设备配置

```bash
# 启用 USB 调试
adb devices -l

# 验证连接
adb shell getprop ro.product.model
```

---

## 🌐 示例平台平台测试

- **测试环境**: `https://app.example.com`
- **正式环境**: 需扫码登录，测试前先问我
- **登录流程**: `/#/auth/login` → 滑块验证 → ***REMOVED*** (已自动填入) → 点击登录
- **滑块**: `[name="captcha-action"]` 拖到轨道最右 → 出现"验证通过" → 再点登录
- **登录后**: 直接访问目标 hash 路由即可，无需重复登录（由 `LoginManager` 管理）
- **常用测试网点**: 鱼你在一起(算力小镇店)
- **常用设备编号**: HB123456
- **页面模块**: 工作台, 订单中心, 财务中心, 设备中心, 运行中心, 用户中心, 供应链

### 自动登录逻辑

当 Web 探索访问 `app.example.com` 域名下的页面时，如果被重定向到：
- `/#/auth/qrcode-login` → 自动切换到 `/#/auth/login`（滑块登录页）
- `/#/auth/login` → 自动执行登录操作（***REMOVED*** + 滑块验证）

```python
# 自动登录检测逻辑
if "/auth/qrcode-login" in current_url:
    # 切换到滑块登录页
    login_url = base_url.split("#")[0] + "#/auth/login"
    page.goto(login_url)
elif "/auth/login" in current_url:
    # 执行自动登录
    do_login(page, context)
```

---

## 🚫 已踩过的坑（避免重复犯错）

### 1. Windows GBK 编码问题
```python
# ❌ 默认 open() 在中文 Windows 上走 GBK，中文乱码
with open("file.json") as f: data = json.load(f)

# ✅ 始终显式指定 UTF-8
with open("file.json", "r", encoding="utf-8") as f: data = json.load(f)
```

### 2. Windows ProactorEventLoop
```python
# ❌ Streamlit/默认 Python 使用 SelectorEventLoop，不支持 subprocess
import asyncio
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
```

### 3. SessionManager vs ExecutionSession
```python
# ❌ SessionManager 没有 new_page() 方法
page = session_manager.new_page()  # AttributeError

# ✅ 使用 ExecutionSession
from src.drivers.session_manager import ExecutionSession
session = ExecutionSession(cdp_endpoint)
page = session.new_page()
```

### 4. adb devices 输出格式
```python
# ❌ 检查 'usb:' 字段
if 'usb:' in line:  # 可能匹配不到

# ✅ 检查 'product:' 或 'model:' 字段
if 'product:' in line or 'model:' in line:
```

### 5. Calicat MCP 需要先打开文件
```python
# ❌ 直接调用 API 会返回错误
get_page_list(file_id)  # "请先在浏览器中打开文件"

# ✅ 先在 Calicat 浏览器中打开设计稿
```

---

## 📁 关键文件索引

| 文件 | 用途 |
|------|------|
| `src/ui/app.py` | Web 入口 + 导航路由 |
| `src/core/explorer/explorer_agent.py` | 探索智能体 |
| `src/adapters/base_adapter.py` | 适配器基类 |
| `src/adapters/web_adapter.py` | Web 适配器 |
| `src/adapters/android_adapter.py` | Android 适配器 |
| `src/adapters/miniprogram_adapter.py` | 小程序适配器 |
| `src/ai/vl_client.py` | VL 视觉模型客户端 |
| `src/storage/knowledge_graph_store.py` | 知识库存储 |
| `.env.vl` | VL 模型配置 |

---

## 🛠️ 常见操作

```bash
# 运行 Web
streamlit run src/ui/app.py

# 运行测试
pytest tests/unit/ -v --tb=short -q

# 真实设备验证
python scripts/test_real_device.py
python scripts/test_android_device.py
python scripts/test_miniprogram_device.py

# VL 集成测试
python scripts/test_vl_integration.py
```

---

## 📋 踩坑记录

| # | 坑 | 解决方案 |
|---|-----|----------|
| 1 | Windows GBK 编码 | 始终指定 `encoding="utf-8"` |
| 2 | ProactorEventLoop | Windows 上设置 `WindowsProactorEventLoopPolicy` |
| 3 | SessionManager 无 new_page | 使用 `ExecutionSession(cdp_endpoint)` |
| 4 | adb devices 输出格式 | 检查 `product:` 而非 `usb:` |
| 5 | Calicat 需先打开文件 | 在浏览器中打开设计稿后再调用 API |
| 6 | VL API 限流 | 添加重试逻辑 + 指数退避 |
