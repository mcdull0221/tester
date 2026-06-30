# 智能体探索性测试平台

> AI 驱动的多端探索性测试平台 — 给它一个目标（URL/APP/小程序），它自主探索、发现问题、生成用例

## 🎯 核心能力

- **三端支持**: Web (Playwright) + Android (adb + Midscene) + 小程序 (adb + VL)
- **AI 驱动**: VL 视觉模型自动分析页面、决策下一步操作
- **需求驱动**: 支持从文档/Figma/Calicat 导入需求，带着需求探索
- **知识沉淀**: 操作经验缓存 + 组件策略库，越用越聪明
- **异步执行**: 探索任务在子进程运行，UI 不卡顿

## 📁 项目结构

```
src/
├── core/                    # 核心引擎
│   ├── explorer/            # 探索引擎（Agent + Vision + Decision）
│   ├── data/                # 测试数据生成
│   ├── comparison/          # 期望对比
│   └── knowledge/           # 知识库业务层
├── adapters/                # 平台适配器
│   ├── base_adapter.py      # 适配器基类
│   ├── web_adapter.py       # Web 适配器 (Playwright)
│   ├── android_adapter.py   # Android 适配器 (adb + Midscene)
│   └── miniprogram_adapter.py # 小程序适配器 (adb + VL)
├── ai/                      # AI 层
│   ├── llm_client.py        # LLM 客户端
│   └── vl_client.py         # VL 视觉模型客户端
├── inputs/                  # 需求输入层
│   └── requirement_aggregator.py
├── storage/                 # 数据存储
│   ├── knowledge_graph_store.py
│   └── case_store.py
└── ui/                      # Streamlit UI
    ├── app.py               # 入口 + 路由
    └── pages/               # 8 个页面
```

## 🚀 快速开始

### 安装依赖

```bash
# Python 依赖
pip install -r requirements.txt

# Node.js 依赖（Midscene）
npm install

# Playwright 浏览器
playwright install chromium

# Android 工具
# 安装 adb 并配置 ANDROID_HOME
```

### 配置环境变量

```bash
# VL 模型配置
export VL_API_BASE="https://ark.cn-beijing.volces.com/api/coding/v1"
export VL_API_KEY="your-api-key"
export VL_MODEL_NAME="doubao-seed-2.0-code"

# LLM 配置
export LLM_API_KEY="your-api-key"
```

### 启动平台

```bash
# Web 界面
streamlit run src/ui/app.py

# CLI 入口
python run.py
```

## 📖 使用指南

### 1. Web 探索

```python
from src.core.explorer.explorer_agent import ExplorerAgent
from src.adapters.web_adapter import WebAdapter

agent = ExplorerAgent()
adapter = WebAdapter()
agent.connect(adapter, "https://example.com")

results = agent.explore("https://example.com", strategy="broad")
print(f"探索完成: {results['steps_taken']} 步")
```

### 2. Android 探索

```python
from src.core.explorer.explorer_agent import ExplorerAgent
from src.adapters.android_adapter import AndroidAdapter

agent = ExplorerAgent()
adapter = AndroidAdapter()
agent.connect(adapter, "auto")  # 自动检测设备

results = agent.explore("auto", strategy="broad")
```

### 3. 小程序探索

```python
from src.core.explorer.explorer_agent import ExplorerAgent
from src.adapters.miniprogram_adapter import MiniProgramAdapter

agent = ExplorerAgent()
adapter = MiniProgramAdapter()
agent.connect(adapter, "wx1234567890abcdef")  # 小程序 AppID

results = agent.explore("wx1234567890abcdef", strategy="broad")
```

### 4. 带需求探索

```python
requirements = {
    "functional_points": ["用户可以搜索商品", "用户可以下单购买"],
    "acceptance_criteria": ["搜索框应支持关键词搜索"],
}

results = agent.explore("https://example.com", requirements=requirements)
```

## 🏗️ 架构设计

### 适配器模式

```
BaseAdapter (统一接口)
├── WebAdapter (Playwright + SessionManager)
├── AndroidAdapter (adb + @midscene/android)
└── MiniProgramAdapter (adb + VL 视觉)
```

### 探索引擎

```
ExplorerAgent
├── connect(adapter, target)    # 连接目标
├── explore(target, requirements) # 运行探索
│   ├── 截图 → VL 分析 → 决策 → 执行
│   └── 循环直到停止条件触发
└── disconnect()                # 断开连接
```

### 知识库

```
KnowledgeGraphStore
├── page_nodes          # 页面节点
├── navigation_edges    # 导航边
├── interaction_cache   # 操作经验缓存
├── interaction_patterns # 组件策略库
├── test_cases          # 测试用例
└── explorations        # 探索会话状态
```

## 🧪 测试

```bash
# 运行所有测试
pytest tests/unit/ -v

# 运行核心测试
pytest tests/unit/test_explorer_agent.py tests/unit/test_adapters.py -v

# 真实设备验证
python scripts/test_real_device.py
python scripts/test_android_device.py
python scripts/test_miniprogram_device.py
```

## 📊 当前状态

| 功能 | 状态 | 说明 |
|------|------|------|
| Web 探索 | ✅ | Playwright + SessionManager |
| Android 探索 | ✅ | adb + @midscene/android |
| 小程序探索 | ✅ | adb + VL 视觉 |
| VL 模型集成 | ✅ | 豆包 Seed VL |
| 需求驱动 | ✅ | 种子用例 + 期望对比 |
| 异步执行 | ✅ | 子进程 + SQLite 状态轮询 |
| UI 界面 | ✅ | 8 个页面 (Streamlit) |

## 📝 文档

| 文档 | 说明 |
|------|------|
| [设计规格](docs/superpowers/specs/2026-06-22-exploratory-testing-platform-redesign.md) | 完整架构设计 |
| [Phase 1a 计划](docs/superpowers/plans/2026-06-22-phase1a-core-restructuring.md) | 核心重构 |
| [Phase 1b 计划](docs/superpowers/plans/2026-06-22-phase1b-async-exploration.md) | 异步化改造 |
| [Phase 2 计划](docs/superpowers/plans/2026-06-22-phase2-android-support.md) | Android 支持 |
| [Phase 3 计划](docs/superpowers/plans/2026-06-22-phase3-miniprogram-support.md) | 小程序支持 |

## 🔧 配置

### VL 模型配置

编辑 `.env.vl`:

```env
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

## 📄 License

MIT License
