"""投喂作业：预算闸门准入、扫页、记账、隔离。

walseg-14 甲路径（hard_break）：
* 入口先过 ``BudgetGate`` 原子预算判定，红线内页帧才进入本流水线；
* 顶破红线的当批只处理红线内前缀，超限后缀在闸门处已丢弃；
* 熔断开启后的整包来页由闸门抛 ``BudgetBreakerOpen``，本流水线不建作业、
  不建页行、不写隔离廊、不建任何缓冲草稿；
* ``used_pages`` 由闸门按入口页帧占用，``formal_pages`` 在这里仅按解码好页递增，
  配额计与正式段卷分账但同源于一次闸门判定。
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from walseg.store.budget import (
    POLICY_HARD_BREAK,
    BudgetBreakerOpen,
    BudgetGate,
    BudgetDecision,
)
from walseg.store.repos import IngestRepo, JournalRepo, QuarantineRepo, SegmentRepo, VolumeRepo
from walseg.store.sqlite_store import SqliteStore
from walseg.wal.constants import PAGE_SIZE
from walseg.wal.page_codec import summarize_records
from walseg.wal.segment_scan import scan_segment_bytes


@dataclass(slots=True)
class IngestOutcome:
    job_key: str
    good_pages: int
    bad_pages: int
    state: str
    # walseg-14 预算闸门扩展字段（均有默认值，旧消费方不受影响）
    admitted_pages: int = 0
    discarded_pages: int = 0
    policy: str = POLICY_HARD_BREAK
    budget_state: str = "armed"
    breaker_open: bool = False
    used_pages_after: int = 0
    quota_pages: int = 0
    formal_pages_after: int = 0


class IngestPipeline:
    def __init__(self, store: SqliteStore) -> None:
        self.store = store
        self.jobs = IngestRepo(store)
        self.volumes = VolumeRepo(store)
        self.segments = SegmentRepo(store)
        self.journal = JournalRepo(store)
        self.quarantine = QuarantineRepo(store)
        self.budget = BudgetGate(store)

    def run(
        self,
        operator_id: int,
        vol_key: str,
        source_name: str,
        raw: bytes,
        strict_crc: bool = True,
    ) -> IngestOutcome:
        volume = self.volumes.by_key(vol_key)
        if volume is None:
            raise ValueError("段卷不存在")
        volume_id = int(volume["id"])
        page_count = len(raw) // PAGE_SIZE

        # 1) 入口原子预算闸门：判定准入前缀 / 顶破锁存 / 熔断硬拒。
        decision = self.budget.admit(
            volume_id=volume_id,
            page_count=page_count,
            operator_id=operator_id,
            source_name=source_name,
        )
        if decision.decision == "reject_open":
            raise BudgetBreakerOpen(decision)

        admitted = int(decision.admitted_pages)
        discarded = int(decision.discarded_pages)
        # 仅对红线内前缀做解码与落账；超限后缀永不进入解码口之后的任何环节。
        process_raw = raw[: admitted * PAGE_SIZE] if admitted < page_count else raw

        # 2) 建作业并扫页（作业只覆盖实际准入的前缀）。
        job_key = f"ing-{secrets.token_hex(6)}"
        job_id = self.jobs.create_job(job_key, operator_id, volume_id, source_name)
        rows = scan_segment_bytes(process_raw, strict_crc=strict_crc)
        good = 0
        bad = 0
        max_epoch = 0
        max_lsn = 0
        for row in rows:
            if row.ok and row.page is not None:
                good += 1
                header = row.page.header
                max_epoch = max(max_epoch, header.epoch)
                max_lsn = max(max_lsn, header.lsn)
                preview = summarize_records(row.page.records)
                self.jobs.add_page_row(job_id, row.index, header.lsn, "accept", None, preview)
            else:
                bad += 1
                code = row.code or "UNKNOWN"
                self.jobs.add_page_row(job_id, row.index, None, "reject", code, [])
                chunk = raw[row.offset : row.offset + 512] if row.offset + 512 <= len(raw) else b""
                self.quarantine.add(volume_id, row.index, code, chunk.hex())
        state = "done" if bad == 0 else "done_with_rejects"
        if decision.breaker_open and discarded > 0:
            state = "done_with_budget_discard"
        elif decision.breaker_open:
            state = "done_trip_redline"
        self.jobs.finish_job(job_id, state, good, bad)
        page_total = good + bad

        # 3) 正式段卷另册记账：只有解码通过的好页增加权威正式页数。
        self.volumes.bump_formal_pages(volume_id, good)
        self.segments.upsert_segment(
            volume_id,
            seg_no=max_epoch or 1,
            epoch=max_epoch or 1,
            path_label=source_name,
            byte_size=len(process_raw),
            page_count=page_total,
            formal_status="formal" if bad == 0 else "mixed",
        )
        detail = f"{source_name}:{good}/{page_total}"
        if discarded:
            detail += f" 预算熔断丢弃超限页{discarded}"
        self.journal.append(volume_id, max_epoch or 1, max_lsn, "ingest", detail)

        fresh = self.volumes.by_key(vol_key)
        formal_after = int(fresh["formal_pages"]) if fresh is not None else int(volume["formal_pages"] or 0) + good
        return IngestOutcome(
            job_key=job_key,
            good_pages=good,
            bad_pages=bad,
            state=state,
            admitted_pages=admitted,
            discarded_pages=discarded,
            policy=POLICY_HARD_BREAK,
            budget_state=decision.budget_state,
            breaker_open=bool(decision.breaker_open),
            used_pages_after=int(decision.used_after),
            quota_pages=int(decision.quota_pages),
            formal_pages_after=formal_after,
        )
