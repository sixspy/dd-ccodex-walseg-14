"""段卷统计面板数据。"""

from __future__ import annotations

from typing import Any

from walseg.store.budget import budget_snapshot
from walseg.store.repos import QuarantineRepo, SegmentRepo, VolumeRepo
from walseg.store.sqlite_store import SqliteStore


def volume_dashboard(store: SqliteStore, vol_key: str) -> dict[str, Any] | None:
    vol_repo = VolumeRepo(store)
    vol_row = vol_repo.by_key(vol_key)
    if vol_row is None:
        return None
    vol = dict(vol_row)
    volume_id = int(vol["id"])
    segments = SegmentRepo(store).list_for_volume(volume_id)
    quarantine = QuarantineRepo(store).list_for_volume(volume_id)
    formal_pages = sum(int(s.get("page_count") or 0) for s in segments if s.get("formal_status") == "formal")
    mixed_pages = sum(int(s.get("page_count") or 0) for s in segments if s.get("formal_status") == "mixed")
    budget = budget_snapshot(vol)
    used = int(vol["used_pages"])
    quota = int(vol["quota_pages"])
    return {
        "vol_key": vol_key,
        "shard_id": int(vol["shard_id"]),
        "quota_pages": quota,
        "used_pages": used,
        "headroom_pages": max(0, quota - used),
        "formal_pages": int(vol.get("formal_pages") or 0),
        "formal_page_estimate": formal_pages,
        "mixed_page_estimate": mixed_pages,
        "segment_count": len(segments),
        "quarantine_rows": len(quarantine),
        "status": vol["status"],
        "note": vol["note"],
        # walseg-14：容量配额计 / 健康条 / 正式段卷三处同账的权威预算块
        "budget": budget,
    }


def all_volume_cards(store: SqliteStore) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for vol in VolumeRepo(store).list_volumes():
        board = volume_dashboard(store, vol["vol_key"])
        if board is not None:
            cards.append(board)
    return cards


def quota_state(used: int, quota: int) -> str:
    if quota <= 0:
        return "unknown"
    ratio = used / quota
    if ratio >= 1.0:
        return "full"
    if ratio >= 0.85:
        return "warn"
    return "ok"


def health_state(used: int, quota: int, breaker_open: bool = False) -> str:
    """健康条三态：green / amber / red（熔断或满额即红，绝不把满载渲染成可写齐套）。"""
    if breaker_open or quota <= 0 or used >= quota:
        return "red"
    if quota and used / quota >= 0.85:
        return "amber"
    return "green"


def narrate_quota(used: int, quota: int) -> str:
    state = quota_state(used, quota)
    if state == "full":
        return "段卷已达配额上限，入口硬熔断，新投喂将被拒绝"
    if state == "warn":
        return "段卷接近配额，请优先扩容或清理混收段"
    return "段卷配额充足"
