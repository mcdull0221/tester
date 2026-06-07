"""Phase 1 - Test data preparation with pluggable strategies.

Strategy pattern: API造数据 / DB直写 / 预置数据池.
Phase 1 scope: Only Preset strategy is functional.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from src.storage.case_model import TestCase
from loguru import logger


@dataclass
class DataContext:
    """Tracks prepared data for cleanup by DataCleaner."""
    prepared_items: list[dict] = field(default_factory=list)
    # Each item: {"type": "preset|api|db", "key": "...", "data": {...}}


class DataPreparer:
    """Test data preparation with pluggable strategies."""

    def __init__(self, pool_path: str = "data/test_data_pool.json"):
        self.pool_path = Path(pool_path)
        self._pool = self._load_pool()

    def _load_pool(self) -> dict:
        """Load the preset data pool from JSON."""
        if self.pool_path.exists():
            try:
                with open(self.pool_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError) as e:
                logger.warning(f"数据池加载失败: {e}，使用空池")
        return {}

    def _save_pool(self):
        """Persist the preset data pool."""
        self.pool_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.pool_path, 'w', encoding='utf-8') as f:
            json.dump(self._pool, f, ensure_ascii=False, indent=2)

    def prepare(self, case: TestCase) -> DataContext:
        """Analyze case data requirements and prepare data.

        Reads the case's remark field for data requirements.
        Format: "data:preset:accounts/admin" or "data:api:create_user"

        Returns DataContext for DataCleaner to use.
        """
        ctx = DataContext()
        remark = case.remark or ""

        # Parse data requirement declarations from remark
        requirements = self._parse_requirements(remark)

        for req in requirements:
            strategy = req.get('strategy', 'preset')
            key = req.get('key', '')

            if strategy == 'preset':
                item = self._prepare_preset(key)
            elif strategy == 'api':
                item = self._prepare_api(key)
            elif strategy == 'db':
                item = self._prepare_db(key)
            else:
                logger.warning(f"未知数据准备策略: {strategy}")
                continue

            if item:
                ctx.prepared_items.append(item)

        if ctx.prepared_items:
            logger.info(f"数据准备完成: {len(ctx.prepared_items)} 项")
        return ctx

    def _parse_requirements(self, remark: str) -> list[dict]:
        """Parse data requirements from case remark."""
        requirements = []
        for line in remark.split('\n'):
            line = line.strip()
            # Format: "data:preset:key" or "data:api:key" or "data:db:key"
            if line.startswith('data:'):
                parts = line.split(':', 2)
                if len(parts) >= 3:
                    requirements.append({
                        'strategy': parts[1],
                        'key': parts[2],
                    })
        return requirements

    # ── Strategy Implementations ──────────────────────────

    def _prepare_preset(self, key: str) -> dict | None:
        """Read data from the preset JSON pool.

        Key format: "category/item_id" e.g. "accounts/admin"
        """
        parts = key.split('/', 1)
        category = parts[0]
        item_key = parts[1] if len(parts) > 1 else ""

        if category not in self._pool:
            logger.warning(f"数据池无此分类: {category}")
            return None

        pool_items = self._pool[category]

        if isinstance(pool_items, list):
            # Find an available item
            for item in pool_items:
                if isinstance(item, dict) and not item.get('_in_use', False):
                    if not item_key or item.get('key') == item_key:
                        item['_in_use'] = True
                        self._save_pool()
                        logger.debug(f"预置数据分配: {category}/{item.get('key', item_key)}")
                        return {
                            'type': 'preset',
                            'key': key,
                            'data': {k: v for k, v in item.items() if not k.startswith('_')},
                            '_pool_item': item,
                            '_category': category,
                        }
        elif isinstance(pool_items, dict):
            if not pool_items.get('_in_use', False):
                pool_items['_in_use'] = True
                self._save_pool()
                return {
                    'type': 'preset',
                    'key': key,
                    'data': {k: v for k, v in pool_items.items() if not k.startswith('_')},
                    '_pool_item': pool_items,
                    '_category': category,
                }

        logger.warning(f"预置数据不可用: {key}")
        return None

    def _prepare_api(self, key: str) -> dict | None:
        """Stub: API-based data creation."""
        logger.info(f"[Stub] API造数据: {key} (Phase 2+ 实现)")
        return None

    def _prepare_db(self, key: str) -> dict | None:
        """Stub: direct database seeding."""
        logger.info(f"[Stub] DB直写数据: {key} (Phase 2+ 实现)")
        return None
