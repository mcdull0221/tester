"""Phase 5 — TAPD bidirectional sync service.

Coordinates push/pull between local DefectStore and TAPD.
"""
from __future__ import annotations

from loguru import logger

from src.integrations.tapd_client import TapdClient
from src.storage.defect_store import DefectStore


class TapdSyncService:
    """Bidirectional sync coordinator between local defects and TAPD.

    Usage:
        service = TapdSyncService()
        service.push_to_tapd("BUG-20260522-0001")
        service.pull_from_tapd()
    """

    def __init__(
        self,
        tapd_client: TapdClient | None = None,
        defect_store: DefectStore | None = None,
        db_path: str = "data/platform.db",
    ):
        self._tapd = tapd_client or TapdClient()
        self._defect_store = defect_store or DefectStore(db_path)
        self._owns_store = defect_store is None

    # ── Push (Local → TAPD) ──────────────────────────────────

    def push_to_tapd(self, bug_id: str) -> str | None:
        """Push a local defect to TAPD. Returns tapd_id or None.

        Updates the local defect's tapd_id field on success.
        """
        defect = self._defect_store.get(bug_id)
        if not defect:
            logger.warning(f"[TapdSync] Defect not found: {bug_id}")
            return None

        # If already linked, update instead
        tapd_id = defect.get("tapd_id", "")
        if tapd_id:
            return self._update_tapd(defect)

        tapd_id = self._tapd.create_bug(defect)
        if tapd_id:
            self._update_local_tapd_id(bug_id, tapd_id)
        return tapd_id

    def push_all_open(self) -> int:
        """Push all open defects without tapd_id to TAPD."""
        defects = self._defect_store.list_open()
        pushed = 0
        for d in defects:
            if not d.get("tapd_id"):
                tapd_id = self._tapd.create_bug(d)
                if tapd_id:
                    self._update_local_tapd_id(d["bug_id"], tapd_id)
                    pushed += 1
        logger.info(f"[TapdSync] Pushed {pushed} defects to TAPD")
        return pushed

    # ── Pull (TAPD → Local) ──────────────────────────────────

    def pull_from_tapd(self, status: str = "") -> int:
        """Pull bug updates from TAPD and sync to local store."""
        bugs = self._tapd.list_bugs(status=status)
        updated = 0
        for bug in bugs:
            tapd_id = str(bug.get("id", ""))
            if not tapd_id:
                continue
            # Find local defect by tapd_id
            local = self._find_by_tapd_id(tapd_id)
            if local:
                self._sync_status_change(local, bug)
                updated += 1
        logger.info(f"[TapdSync] Pulled {updated} updates from TAPD")
        return updated

    def sync_status(self, bug_id: str) -> bool:
        """Sync defect status to TAPD on local status change."""
        defect = self._defect_store.get(bug_id)
        if not defect:
            return False

        tapd_id = defect.get("tapd_id", "")
        if not tapd_id:
            # Auto-push if not yet on TAPD
            new_tapd_id = self._tapd.create_bug(defect)
            if new_tapd_id:
                self._update_local_tapd_id(bug_id, new_tapd_id)
            return bool(new_tapd_id)

        return self._update_tapd(defect)

    # ── Internal ─────────────────────────────────────────────

    def _update_tapd(self, defect: dict) -> str | None:
        """Update an existing TAPD bug with current local state."""
        tapd_id = defect.get("tapd_id", "")
        if not tapd_id:
            return None

        fields = {
            "status": TapdClient.map_status_local_to_tapd(defect.get("status", "")),
            "description": defect.get("description", ""),
        }
        ok = self._tapd.update_bug(tapd_id, fields)
        return tapd_id if ok else None

    def _update_local_tapd_id(self, bug_id: str, tapd_id: str) -> None:
        """Write tapd_id back to local DefectStore."""
        import sqlite3
        try:
            self._defect_store._conn.execute(
                "UPDATE defects SET tapd_id = ? WHERE bug_id = ?",
                (tapd_id, bug_id),
            )
            self._defect_store._conn.commit()
        except Exception as e:
            logger.warning(f"[TapdSync] Failed to update tapd_id for {bug_id}: {e}")

    def _find_by_tapd_id(self, tapd_id: str) -> dict | None:
        """Find local defect by TAPD ID."""
        row = self._defect_store._conn.execute(
            "SELECT * FROM defects WHERE tapd_id = ?", (tapd_id,)
        ).fetchone()
        return dict(row) if row else None

    def _sync_status_change(self, local_defect: dict, tapd_bug: dict) -> None:
        """Apply TAPD status change to local defect."""
        tapd_status = tapd_bug.get("status", "")
        local_status = TapdClient.map_status_tapd_to_local(tapd_status)
        if local_status != local_defect.get("status", ""):
            try:
                self._defect_store.update_status(
                    local_defect["bug_id"], local_status
                )
            except ValueError as e:
                logger.warning(f"[TapdSync] Status sync blocked: {e}")

    def close(self) -> None:
        if self._owns_store and self._defect_store:
            self._defect_store.close()
