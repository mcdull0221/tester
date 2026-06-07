"""Phase 1 - Test data cleanup.

Reverses data preparation. Takes DataContext from DataPreparer.
"""
import json
from pathlib import Path

from src.drivers.data_preparer import DataContext
from loguru import logger


class DataCleaner:
    """Test data cleanup after execution."""

    def __init__(self, pool_path: str = "data/test_data_pool.json"):
        self.pool_path = Path(pool_path)
        self._pool = None  # Lazy load

    def _load_pool(self) -> dict:
        """Load pool for modification."""
        if self._pool is None:
            if self.pool_path.exists():
                try:
                    with open(self.pool_path, 'r', encoding='utf-8') as f:
                        self._pool = json.load(f)
                except (json.JSONDecodeError, OSError) as e:
                    logger.warning(f"数据池加载失败: {e}")
                    self._pool = {}
            else:
                self._pool = {}
        return self._pool

    def _save_pool(self):
        """Persist pool changes."""
        if self._pool is not None:
            self.pool_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.pool_path, 'w', encoding='utf-8') as f:
                json.dump(self._pool, f, ensure_ascii=False, indent=2)

    def cleanup(self, context: DataContext) -> bool:
        """Clean up all prepared data. Returns True if all cleaned."""
        if not context.prepared_items:
            logger.debug("无数据需要清理")
            return True

        all_cleaned = True
        for item in context.prepared_items:
            strategy = item.get('type', 'preset')

            if strategy == 'preset':
                ok = self._cleanup_preset(item)
            elif strategy == 'api':
                ok = self._cleanup_api(item)
            elif strategy == 'db':
                ok = self._cleanup_db(item)
            else:
                logger.warning(f"未知清理策略: {strategy}")
                ok = False

            if not ok:
                all_cleaned = False

        if all_cleaned:
            logger.info(f"数据清理完成: {len(context.prepared_items)} 项")
        else:
            logger.warning(f"数据清理部分失败")

        return all_cleaned

    # ── Strategy Implementations ──────────────────────────

    def _cleanup_preset(self, item: dict) -> bool:
        """Release preset data back to pool."""
        pool_item = item.get('_pool_item')
        if pool_item and '_in_use' in pool_item:
            pool_item['_in_use'] = False
            self._load_pool()
            self._save_pool()
            logger.debug(f"预置数据已释放: {item.get('key', 'unknown')}")
            return True
        return True  # Already released or not tracked

    def _cleanup_api(self, item: dict) -> bool:
        """Stub: undo API-created data."""
        logger.info(f"[Stub] API数据清理: {item.get('key', 'unknown')} (Phase 2+ 实现)")
        return True

    def _cleanup_db(self, item: dict) -> bool:
        """Stub: undo DB-seeded data."""
        logger.info(f"[Stub] DB数据清理: {item.get('key', 'unknown')} (Phase 2+ 实现)")
        return True
