# AGENTS.md

## Quick Start

```bash
# Web UI
streamlit run src/ui/app.py

# Tests (core, ~250 pass)
pytest tests/unit/ -v --tb=short -q

# Midscene Bridge (Node.js subprocess, auto-started by adapter)
node scripts/midscene_bridge.js
```

## Architecture

Python 3.13+ + Streamlit UI + Midscene.js (Node subprocess) + SQLite.

**Explorer loop**: `ExplorerAgent.explore()` → adapter (MidsceneBridge HTTP) → strategy.decide() → aiAct → record step → extract experience → inject rules into next exploration.

**Key modules**:
- `src/core/explorer/` — agent, strategies, rule_engine, experience_extractor, report_generator
- `src/adapters/midscene_web_adapter.py` — bridge client, login handling
- `src/drivers/midscene_bridge.py` — Node.js subprocess HTTP client
- `src/storage/experience_store.py` — rules, defect patterns, metrics (platform-isolated)
- `src/storage/knowledge_graph_store.py` — exploration paths, steps, pages, test cases
- `src/ui/app.py` — Streamlit entry, custom routing via `page_map` dict (NOT `pages/` dir)

## Critical Gotchas

**Windows GBK**: Always `open(..., encoding="utf-8")`. Default `open()` uses GBK on Chinese Windows.

**Streamlit routing**: Uses `page_map` dict in `app.py`, NOT Streamlit's native `pages/` directory. Never add files to `src/ui/pages/` expecting auto-routing.

**.env load order**: `.env` → `.env.vl` → `.env.midscene`. Later files override earlier ones. If `MIDSCENE_MODEL_FAMILY` is wrong in `.env`, it overrides `.env.midscene`.

**Midscene Bridge**: Python spawns Node.js subprocess. Health check uses GET (not POST) to `/api/health`. Process may crash under long exploration — add retry logic.

**Platform isolation**: Rules are filtered by `platform` field in `exploration_rules` table. Web rules don't leak to Android, etc.

**Login credentials**: Passed via `adapter.connect(username=..., password=...)`. Auto-detects slider captcha via aiQuery.留空则不自动登录。

## Test Commands

```bash
# All core tests (exclude pre-existing broken modules)
pytest tests/unit/test_explorer_agent.py tests/unit/test_strategies.py tests/unit/test_experience_store.py tests/unit/test_rule_engine.py tests/unit/test_rag_search.py tests/unit/test_report_generator.py -v --tb=short -q

# Single test file
pytest tests/unit/test_explorer_agent.py -v --tb=short -q
```

**Pre-existing broken test files** (reference deleted modules — ignore these):
`test_analytics`, `test_mcp_sync_pipeline`, `test_execution_scheduler`, `test_acceptance`, `test_assertion_handler`, `test_basic_assertion`, `test_case_generator`, `test_context_manager`, `test_cron_scheduler`, `test_defect_loop`, `test_diagnostic`, `test_doc_index_store`, `test_dom_crawler`, `test_embedding_provider`, `test_experiment_store`, `test_explorer_handler`, `test_feishu_client`, `test_hybrid_runner`, `test_knowledge_manager`, `test_midscene_runner`, `test_network_recorder`, `test_parsers*`, `test_plan_store`, `test_pokb*`, `test_rag_engine`, `test_regression_assertion`, `test_requirement_reviewer`, `test_semantic_assertion`, `test_stitch_client`, `test_storage_extended`, `test_swagger_parser`, `test_tapd_client`
