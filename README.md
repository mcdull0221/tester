# 智能体自动化测试平台

> AI驱动的一站式自动化测试平台 — 从需求文档到用例生成、自动执行、缺陷闭环

## 文档导航

| 文档 | 说明 |
|------|------|
| [01-表结构设计.md](docs/01-表结构设计.md) | 用例库、执行记录、缺陷等6张核心表设计 |
| [02-开发设计文档.md](docs/02-开发设计文档.md) | 完整架构设计、技术栈、开发路线图 |

## 快速开始 (开发中)

```bash
# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium

# 配置环境变量
cp config/.env.example config/.env
# 编辑 config/.env 填入必要配置

# 导入历史用例
python scripts/import_excel_cases.py --input data/cases/历史用例.xlsx
python scripts/import_xmind_cases.py --input data/cases/测试场景.xmind

# 初始化知识库
python scripts/init_knowledge_base.py --project 项目名称

# 生成用例
python -m src.agents.case_generator --module 登录模块

# 执行用例
python scripts/run_test_plan.py --plan-id PLAN-xxx
```

## 技术栈

- **语言**: Python 3.11+
- **Web自动化**: Playwright
- **小程序自动化**: miniprogram-automator
- **AI**: Claude Agent SDK
- **向量数据库**: ChromaDB
- **存储**: Excel (openpyxl) + SQLite
- **通知**: 飞书 Webhook / lark-cli

## 当前状态

📋 **设计阶段** — 架构文档编写完成，即将进入 Phase 0 基础搭建
