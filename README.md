# 智能体自动化测试平台

> AI 驱动的多端探索性测试平台 — 给它一个目标（URL/APP/小程序），它自主探索、发现问题、生成用例

## 核心能力

- **AI 自主探索**: VL 视觉模型分析页面 → LLM Brain 决策 → Midscene 执行操作 → 自动发现缺陷
- **Brain 架构**: LLM 自主决策 + 启发式规则降级 + 5 盲区改进（上下文/风险/Oracle/学习/覆盖度）
- **三端支持**: Web (Playwright) + Android (adb + Midscene) + 小程序 (adb + VL)
- **用例自动生成**: 从页面交互元素生成测试用例（列表页/表单页/详情页/仪表盘）
- **经验沉淀**: 探索规则/缺陷模式/聪明度指标，越用越聪明
- **知识图谱**: 页面节点/导航边/探索路径/步骤，完整记录探索过程

## 快速开始

### 环境要求

- Python 3.13+
- Node.js（Midscene Bridge）
- Playwright + Chromium

### 安装依赖

```bash
pip install -r requirements.txt
npm install
playwright install chromium
```

### 配置环境变量

```bash
# VL 视觉模型（必须）
export MIDSCENE_MODEL_NAME="doubao-seed-2.0-code"
export MIDSCENE_MODEL_BASE_URL="https://ark.cn-beijing.volces.com/api/coding/v3"
export MIDSCENE_MODEL_API_KEY="your-api-key"

# LLM 决策模型（可选，降级到启发式规则）
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://ark.cn-beijing.volces.com/api/v3"
```

### 启动平台

```bash
# Web 界面（推荐）
streamlit run src/ui/app.py

# CLI
python run.py dashboard
```

## 使用方式

### Web UI（7 个页面）

| 页面 | 功能 |
|------|------|
| 仪表板 | KPI 概览 + 聪明度指标 + Token 用量 |
| 新建探索 | 配置目标 URL/策略/步数，启动 AI 探索 |
| 探索地图 | 力导向图可视化探索树（节点+连线） |
| 测试用例 | CRUD + 导入导出 + 探索用例自动同步 |
| 执行历史 | 探索记录列表 + 状态过滤 |
| 测试报告 | 探索结果 + 截图 + 缺陷列表 |
| 系统设置 | LLM/平台/设备配置 |

### CLI 命令

```bash
# AI 探索
python run.py agent explore --url https://example.com --strategy broad --max-steps 50

# 用例管理
python run.py list                              # 列出用例
python run.py import --type excel -i file.xlsx  # 导入
python run.py export -o cases.xlsx              # 导出

# AI 功能
python run.py generate --module 登录模块         # AI 生成用例
python run.py review --case-id TC-xxx           # AI 评审用例
python run.py diagnose --exec-id EXEC-xxx       # AI 诊断失败

# 报告
python run.py report --plan-id PLAN-xxx --format html
python run.py analytics --days 30
```

### Python API

```python
from src.core.explorer.explorer_agent import ExplorerAgent
from src.adapters.midscene_web_adapter import MidsceneWebAdapter

agent = ExplorerAgent()
adapter = MidsceneWebAdapter()
agent.connect(adapter, "https://example.com", headless=True)

results = agent.explore(
    "https://example.com",
    strategy="broad",
    max_steps=50,
)
print(f"探索完成: {results['steps_taken']} 步, {results['cases_generated']} 用例")
```

## 架构设计

```
┌─────────────────────────────────────────────────────────┐
│                    用户入口层                             │
│  Streamlit UI (7页面)  │  CLI (25+命令)  │  Python API   │
├─────────────────────────────────────────────────────────┤
│                    智能体层                               │
│  ExplorerAgent (探索主控)  │  TestAgent (4模式路由)        │
├─────────────────────────────────────────────────────────┤
│                    Brain 架构                             │
│  LLMBrain → AgentLoop → DecisionEngine                  │
│  ├── HeuristicRules (6条快速规则 <100ms)                  │
│  ├── VLQuotaManager (动态配额)                            │
│  ├── StateManager (会话状态)                              │
│  ├── SystemMap (系统理解)                                 │
│  ├── FeatureFlowTracker (流程追踪)                        │
│  ├── AdaptiveLearner (自适应学习)                         │
│  ├── ErrorRecovery (8种错误恢复)                          │
│  └── 5盲区: ContextCollector / RiskAssessor /             │
│            OracleEngine / LearningLoop / CoverageModel    │
├─────────────────────────────────────────────────────────┤
│                    执行驱动层                              │
│  Adapter (适配器)              │  Driver (驱动)            │
│  ├── MidsceneWebAdapter       │  ├── MidsceneBridge       │
│  ├── WebAdapter               │  ├── ApiRunner            │
│  ├── AndroidAdapter           │  ├── HybridRunner         │
│  ├── MiniProgramAdapter       │  └── SessionManager       │
│  └── HarmonyAdapter           │                           │
├─────────────────────────────────────────────────────────┤
│                    存储层                                 │
│  CaseStore (platform.db)  │  KnowledgeGraphStore         │
│  (用例CRUD/导入导出)       │  (knowledge_graph.db)        │
│                            │  (页面/路径/步骤/用例)        │
│  ExperienceStore (experience.db)                         │
│  (规则/缺陷模式/指标)                                     │
├─────────────────────────────────────────────────────────┤
│                    AI / 外部服务                          │
│  VL模型(视觉)  │  LLM API(决策)  │  Figma/Calicat(MCP)   │
└─────────────────────────────────────────────────────────┘
```

### 探索流程

```
用户配置 (URL/策略/步数)
  → ExplorerAgent.explore()
    → MidsceneWebAdapter.connect()
    → 循环 (每步):
        → query_page()          VL 分析页面结构
        → decision_engine       决策操作 (启发式/VL/降级)
        → aiAct()               执行操作
        → _record_step()        记录步骤
        → _record_page()        记录页面
        → _record_edge()        记录导航边
        → test_case_designer    生成测试用例
        → _check_display_defect 检测显示缺陷
    → _finalize_path()          完成路径统计
    → _extract_experience()     提取规则/模式
    → _generate_report()        生成报告
```

## 数据库

3 个独立 SQLite 数据库：

| 数据库 | 表数 | 用途 |
|--------|------|------|
| `platform.db` | 1 | 测试用例 CRUD + 导入导出 |
| `knowledge_graph.db` | 11 | 探索路径/页面/步骤/用例/缺陷 |
| `experience.db` | 4 | 规则/缺陷模式/经验摘要/指标 |

### knowledge_graph.db 核心表

| 表 | 说明 |
|----|------|
| `page_tree_nodes` | 页面节点（复合主键 url+page_type） |
| `navigation_edges` | 页面间导航关系 |
| `exploration_paths` | 探索路径（含统计） |
| `exploration_steps` | 探索步骤详情 |
| `test_cases` | 探索生成的测试用例 |
| `bugs` | 发现的缺陷 |

## 项目结构

```
src/
├── core/                    # 核心引擎
│   └── explorer/            # 探索引擎（31个文件，Brain架构）
│       ├── explorer_agent.py    # 主控 Agent
│       ├── agent_loop.py        # 自主决策循环
│       ├── llm_brain.py         # LLM 大脑
│       ├── strategies.py        # 3种探索策略
│       ├── decision_engine.py   # 统一决策引擎
│       ├── heuristic_rules.py   # 启发式规则库
│       ├── test_case_designer.py # 用例生成器
│       ├── experience_extractor.py # 经验提取
│       └── brain/ (分散)        # 5盲区组件
├── storage/                 # 存储层
│   ├── case_store.py        # 用例 CRUD + 探索用例同步
│   ├── knowledge_graph_store.py # 知识图谱（11表）
│   └── experience_store.py  # 经验存储（4表）
├── adapters/                # 平台适配器（6种）
├── drivers/                 # 执行驱动（10个文件）
├── agents/                  # AI 智能体
├── ui/                      # Streamlit UI（7页面）
├── cli/                     # CLI 命令（25+子命令）
├── ai/                      # LLM 客户端
└── utils/                   # 配置/日志/工具
```

## 测试

```bash
# 核心测试（101个通过）
pytest tests/unit/test_explorer_agent.py tests/unit/test_strategies.py \
  tests/unit/test_experience_store.py tests/unit/test_rule_engine.py \
  tests/unit/test_rag_search.py tests/unit/test_report_generator.py \
  tests/unit/test_state_manager.py tests/unit/test_action_feedback.py \
  tests/unit/test_error_recovery.py tests/unit/test_system_map.py \
  tests/unit/test_feature_flow_tracker.py tests/unit/test_heuristic_rules.py \
  tests/unit/test_vl_quota_manager.py tests/unit/test_decision_engine.py \
  tests/unit/test_adaptive_learner.py tests/unit/test_context_collector.py \
  tests/unit/test_risk_assessor.py tests/unit/test_oracle_engine.py \
  tests/unit/test_coverage_model.py tests/unit/test_learning_loop.py \
  -v --tb=short -q
```

## 依赖

| 类别 | 包 | 版本 |
|------|-----|------|
| Web 自动化 | playwright | >= 1.48 |
| DOM 解析 | beautifulsoup4, lxml | >= 4.12, >= 5.3 |
| AI | openai, anthropic | >= 1.50, >= 0.50 |
| 向量库 | chromadb | >= 0.5 |
| Web UI | streamlit | >= 1.40 |
| 日志 | loguru | >= 0.7 |
| 测试 | pytest, pytest-cov | >= 8.0, >= 5.0 |

完整依赖见 `requirements.txt`（22个包）。

## 配置文件

| 文件 | 说明 |
|------|------|
| `.env` | 主配置（LLM/飞书/TAPD） |
| `.env.vl` | VL 视觉模型配置 |
| `.env.midscene` | Midscene 模型配置 |
| `config/config.yaml` | 应用配置 |

加载顺序：`.env` → `.env.vl` → `.env.midscene`（后者覆盖前者）

## 文档

| 文档 | 说明 |
|------|------|
| `docs/CODE_WIKI.md` | 完整代码 Wiki（架构/模块/Schema/依赖） |
| `docs/DEV_LOG.md` | 开发日志 |
| `docs/交接文档.md` | 项目交接文档 |
| `docs/使用指南.md` | 平台使用指南 |
| `AGENTS.md` | 项目说明 + 测试命令 |

## 已知问题

| 问题 | 说明 |
|------|------|
| Windows GBK | 所有 `open()` 必须 `encoding="utf-8"` |
| VL 性能瓶颈 | 单步 VL 调用 10-30秒，探索易超时 |
| Midscene Bridge | Node.js 子进程可能崩溃，需重试逻辑 |
| Streamlit 路由 | 使用 `page_map` dict，非原生 `pages/` 目录 |

## License

MIT License
