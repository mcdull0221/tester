"""Phase 0 - Configuration loader"""
from dataclasses import dataclass
from pathlib import Path
import os
import sys
import warnings
import yaml


BASE_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = BASE_DIR / "config"
PROMPTS_DIR = BASE_DIR / "prompts"


@dataclass
class ConfigWarning:
    """A non-fatal configuration issue discovered during validation."""
    level: str  # "error" | "warning"
    category: str  # "env_var" | "directory" | "value" | "import"
    message: str


def load_config() -> dict:
    """Load main config from config.yaml, with env var overrides."""
    # Bootstrap: load .env so os.getenv works in library mode too
    try:
        from dotenv import load_dotenv as _load_dotenv
        _load_dotenv(override=False)
    except ImportError:
        pass

    config_path = CONFIG_DIR / "config.yaml"
    if not config_path.exists():
        return _default_config()

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f) or {}

    # Env var overrides for secrets
    if os.getenv('TAPD_API_USER'):
        config.setdefault('integrations', {}).setdefault('tapd', {})['api_user'] = os.getenv('TAPD_API_USER')
    if os.getenv('TAPD_API_PASSWORD'):
        config.setdefault('integrations', {}).setdefault('tapd', {})['api_password'] = os.getenv('TAPD_API_PASSWORD')
    if os.getenv('FEISHU_WEBHOOK_URL'):
        config.setdefault('integrations', {}).setdefault('feishu', {})['webhook_url'] = os.getenv('FEISHU_WEBHOOK_URL')

    return config


def get_target_url() -> str:
    """Get the target application URL from config."""
    config = load_config()
    return config.get('target', {}).get('base_url', 'https://app.example.com')


# ── Phase 2: Knowledge Base & Generation Config ───────────────────────

def get_embedding_config() -> dict:
    """Get embedding provider configuration (env var overrides config)."""
    config = load_config()
    kb = config.get('knowledge_base', {})
    emb = kb.get('embedding', {})
    return {
        'provider': os.getenv('EMBEDDING_PROVIDER', emb.get('provider', 'stub')),
        'model': os.getenv('OPENAI_EMBEDDING_MODEL', emb.get('model', 'text-embedding-3-small')),
        'local_model': os.getenv('LOCAL_EMBEDDING_MODEL', emb.get('local_model', 'BAAI/bge-m3')),
    }


def get_retrieval_config() -> dict:
    """Get RAG retrieval configuration."""
    config = load_config()
    return config.get('retrieval', {
        'top_k': 8,
        'similarity_threshold': 0.65,
        'hybrid_search': {'enabled': True, 'bm25_weight': 0.3},
        'rerank': {'enabled': False, 'model': ''},
    })


def get_generation_config() -> dict:
    """Get case generation configuration."""
    config = load_config()
    return config.get('case_generation', {
        'max_cases_per_batch': 10,
        'retrieval_top_k': 8,
        'auto_approve_threshold': 0.85,
        'default_review_status': '待评审',
        'default_source_type': 'AI生成',
        'pokb_binding': {'enabled': True, 'selector_strategy': '智能推断'},
    })


def get_prompt_templates_dir() -> Path:
    """Get the prompt templates directory, creating it if needed."""
    prompts_dir = PROMPTS_DIR
    prompts_dir.mkdir(parents=True, exist_ok=True)
    return prompts_dir


def get_mcp_config() -> dict:
    """Get MCP connector configuration (env var overrides config)."""
    config = load_config()
    mcp = config.get('mcp', {})

    figma = mcp.get('figma', {})
    calicat = mcp.get('calicat', {})

    return {
        'figma': {
            'enabled': figma.get('enabled', False),
            'server_url': os.getenv('FIGMA_MCP_URL', figma.get('server_url', 'https://mcp.figma.com/mcp')),
            'timeout': int(figma.get('timeout', 60)),
            'auto_sync': figma.get('auto_sync_on_connect', False),
        },
        'calicat': {
            'enabled': calicat.get('enabled', False),
            'server_url': os.getenv('CALICAT_MCP_URL', calicat.get('server_url', 'https://www.calicat.cn/mcp')),
            'timeout': int(calicat.get('timeout', 60)),
            'auto_sync': calicat.get('auto_sync_on_connect', False),
        },
    }


def get_notification_config() -> dict:
    """Get notification configuration.

    Returns:
        Dict with boolean flags for each notification trigger.
        All default to False — notifications are opt-in per trigger type.
    """
    config = load_config()
    notif = config.get("notification", {})
    return {
        "on_plan_complete": bool(notif.get("on_plan_complete", False)),
        "on_p0_p1_failure": bool(notif.get("on_p0_p1_failure", False)),
        "on_bug_created": bool(notif.get("on_bug_created", False)),
        "on_bug_resolved": bool(notif.get("on_bug_resolved", False)),
        "on_acceptance_complete": bool(notif.get("on_acceptance_complete", False)),
    }


def get_chunking_config() -> dict:
    """Get text chunking configuration."""
    config = load_config()
    kb = config.get('knowledge_base', {})
    return kb.get('chunking', {
        'chunk_size': 800,
        'chunk_overlap': 100,
        'strategy': 'semantic',
    })


def get_chroma_config() -> dict:
    """Get ChromaDB configuration."""
    config = load_config()
    kb = config.get('knowledge_base', {})
    return kb.get('chroma', {
        'persist_dir': 'data/chroma_db',
        'collection_name': 'test_knowledge',
    })


def get_llm_config() -> dict:
    """Get LLM configuration with env var overrides."""
    config = load_config()
    ai = config.get('ai', {})
    return {
        'provider': os.getenv('LLM_PROVIDER', 'auto'),
        'generation_model': os.getenv('CASE_GENERATION_MODEL', ai.get('generation_model', 'sonnet')),
        'execution_model': os.getenv('EXECUTION_MODEL', ai.get('execution_model', 'sonnet')),
        'diagnostic_model': os.getenv('DIAGNOSTIC_MODEL', ai.get('diagnostic_model', 'sonnet')),
        'review_model': os.getenv('REVIEW_MODEL', ai.get('review_model', 'haiku')),
        'max_tokens_per_call': int(ai.get('max_tokens_per_call', 4096)),
        'temperature': ai.get('temperature', {
            'generation': 0.3,
            'execution': 0.1,
            'diagnostic': 0.5,
        }),
    }


def get_midscene_config() -> dict:
    """Get Midscene visual model configuration with env var overrides.

    Returns:
        Dict with Midscene settings: enabled, model_name, base_url, api_key,
        model_family, max_tokens, temperature, timeout_ms.
    """
    config = load_config()
    mc = config.get('midscene', {})
    return {
        'enabled': os.getenv('MIDSCENE_ENABLED', str(mc.get('enabled', False))).lower() == 'true',
        'model_name': os.getenv('MIDSCENE_MODEL_NAME', mc.get('model_name', 'qwen3.6-plus')),
        'base_url': os.getenv('MIDSCENE_MODEL_BASE_URL', mc.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1')),
        'api_key': os.getenv('MIDSCENE_MODEL_API_KEY', mc.get('api_key', '')),
        'model_family': os.getenv('MIDSCENE_MODEL_FAMILY', mc.get('model_family', 'qwen3.6')),
        'max_tokens': int(os.getenv('MIDSCENE_MAX_TOKENS', str(mc.get('max_tokens', 4096)))),
        'temperature': float(mc.get('temperature', 0.1)),
        'timeout_ms': int(os.getenv('MIDSCENE_TIMEOUT_MS', str(mc.get('timeout_ms', 30000)))),
    }


def _default_config() -> dict:
    return {
        'target': {
            'base_url': 'https://app.example.com',
            'login_url': 'https://app.example.com/#/auth/login',
        },
        'execution': {
            'headless': False,   # Phase 0: visible browser for debugging
            'viewport_width': 1920,
            'viewport_height': 1080,
            'default_timeout': 30,
            'max_retries': 0,    # Phase 0: no auto-retry, we want to see failures
        },
        'storage': {
            'excel_path': 'data/cases/测试用例库.xlsx',
            'pokb_db': 'data/pokb.db',
            'screenshot_dir': 'data/screenshots',
        },
        'logging': {
            'level': 'DEBUG',
            'log_dir': 'logs',
        }
    }


# ── Config Validation ──────────────────────────────────────


def save_config(config: dict) -> None:
    """Save configuration dict back to config.yaml."""
    config_path = CONFIG_DIR / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def update_env_var(key: str, value: str) -> None:
    """Update or add an environment variable in the .env file.

    Args:
        key: The environment variable name (e.g., 'OPENAI_API_KEY').
        value: The value to set. Pass empty string to comment out.
    """
    env_path = BASE_DIR / ".env"

    if not env_path.exists():
        env_path.write_text(f"{key}={value}\n", encoding='utf-8')
        return

    lines = env_path.read_text(encoding='utf-8').split('\n')
    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped.startswith(f"# {key}="):
            lines[i] = f"{key}={value}" if value else f"# {key}="
            found = True
            break
    if not found:
        lines.append(f"{key}={value}" if value else f"# {key}=")

    env_path.write_text('\n'.join(lines), encoding='utf-8')


def validate_config(exit_on_error: bool = False) -> list[ConfigWarning]:
    """Validate the platform configuration and return a list of warnings.

    Checks:
      - Required environment variables present
      - Data directories exist (or can be created)
      - Numeric values within reasonable ranges
      - Optional package imports for optional features

    Args:
        exit_on_error: If True, sys.exit(1) when errors are found.

    Returns:
        List of ConfigWarning objects (empty = all good).
    """
    issues: list[ConfigWarning] = []

    # ── 1. Environment Variables ────────────────────────────
    # At least one LLM provider must be configured
    has_anthropic = bool(os.getenv("ANTHROPIC_API_KEY"))
    has_openai = bool(os.getenv("OPENAI_API_KEY"))
    has_deepseek = bool(os.getenv("DEEPSEEK_API_KEY"))

    if not (has_anthropic or has_openai or has_deepseek):
        issues.append(ConfigWarning(
            level="warning",
            category="env_var",
            message="未配置 LLM API Key (ANTHROPIC_API_KEY / OPENAI_API_KEY / DEEPSEEK_API_KEY)。"
                    "AI 功能将使用 Stub 模式。"
        ))

    # Check embedding configuration
    emb_provider = os.getenv("EMBEDDING_PROVIDER", "")
    if not emb_provider:
        # Default is stub, which is fine
        pass

    # Check MCP tokens if connectors enabled
    mcp_config = get_mcp_config()
    for conn_name, cfg in mcp_config.items():
        token_env = f"{conn_name.upper()}_ACCESS_TOKEN"
        if cfg.get("enabled") and not os.getenv(token_env):
            issues.append(ConfigWarning(
                level="warning",
                category="env_var",
                message=f"MCP 连接器 '{conn_name}' 已启用但 {token_env} 未设置。"
                        f"将回退到 Stub 模式。"
            ))

    # ── 2. Directory Existence ──────────────────────────────
    data_dir = BASE_DIR / "data"
    required_dirs = [
        (data_dir / "cases", "测试用例数据目录"),
        (data_dir / "screenshots", "截图存储目录"),
        (BASE_DIR / "logs", "日志目录"),
    ]

    for dir_path, desc in required_dirs:
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except (OSError, PermissionError) as e:
            issues.append(ConfigWarning(
                level="error",
                category="directory",
                message=f"无法创建{desc}: {dir_path} — {e}"
            ))

    # Check config directory
    if not (CONFIG_DIR / "config.yaml").exists():
        issues.append(ConfigWarning(
            level="warning",
            category="directory",
            message=f"配置文件不存在: {CONFIG_DIR / 'config.yaml'}。使用默认配置。"
        ))

    # ── 3. Value Constraints ────────────────────────────────
    config = load_config()

    timeout = config.get("execution", {}).get("default_timeout", 30)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        issues.append(ConfigWarning(
            level="error",
            category="value",
            message=f"execution.default_timeout 必须 > 0，当前值: {timeout}"
        ))
    elif timeout > 300:
        issues.append(ConfigWarning(
            level="warning",
            category="value",
            message=f"execution.default_timeout = {timeout}s 偏高，"
                    f"建议不超过 300s 以防止测试挂起"
        ))

    viewport_w = config.get("execution", {}).get("viewport_width", 1920)
    viewport_h = config.get("execution", {}).get("viewport_height", 1080)
    if not isinstance(viewport_w, int) or viewport_w < 320:
        issues.append(ConfigWarning(
            level="error", category="value",
            message=f"viewport_width 必须 >= 320，当前值: {viewport_w}"
        ))
    if not isinstance(viewport_h, int) or viewport_h < 240:
        issues.append(ConfigWarning(
            level="error", category="value",
            message=f"viewport_height 必须 >= 240，当前值: {viewport_h}"
        ))

    max_retries = config.get("execution", {}).get("max_retries", 0)
    if not isinstance(max_retries, int) or max_retries < 0:
        issues.append(ConfigWarning(
            level="error", category="value",
            message=f"max_retries 必须 >= 0，当前值: {max_retries}"
        ))

    # ── 4. Optional Package Checks ──────────────────────────
    # sentence-transformers for local embedding
    emb_cfg = get_embedding_config()
    if emb_cfg.get("provider") == "local":
        try:
            import sentence_transformers  # noqa: F401
        except ImportError:
            issues.append(ConfigWarning(
                level="warning",
                category="import",
                message="嵌入提供者设置为 'local' 但 sentence-transformers 未安装。"
                        "请运行: pip install sentence-transformers"
            ))

    # WeasyPrint for PDF reports (optional — needs GTK on Linux/macOS)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            import weasyprint  # noqa: F401
        except (ImportError, OSError, KeyError):
            pass  # PDF export is optional; GTK/system deps may be missing

    # ── Output & Exit ───────────────────────────────────────
    errors = [i for i in issues if i.level == "error"]
    if exit_on_error and errors:
        for e in errors:
            print(f"[CONFIG ERROR] [{e.category}] {e.message}", file=sys.stderr)
        sys.exit(1)

    return issues
