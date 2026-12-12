"""建表语句。"""

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'loader',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    operator_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY(operator_id) REFERENCES operators(id)
);

CREATE TABLE IF NOT EXISTS segment_volumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vol_key TEXT NOT NULL UNIQUE,
    shard_id INTEGER NOT NULL,
    quota_pages INTEGER NOT NULL,
    used_pages INTEGER NOT NULL DEFAULT 0,
    formal_pages INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    budget_policy TEXT NOT NULL DEFAULT 'hard_break',
    budget_state TEXT NOT NULL DEFAULT 'armed',
    tripped_at TEXT NOT NULL DEFAULT '',
    trip_reason TEXT NOT NULL DEFAULT '',
    discarded_pages INTEGER NOT NULL DEFAULT 0,
    rejected_requests INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS segment_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    seg_no INTEGER NOT NULL,
    epoch INTEGER NOT NULL,
    path_label TEXT NOT NULL,
    byte_size INTEGER NOT NULL DEFAULT 0,
    page_count INTEGER NOT NULL DEFAULT 0,
    formal_status TEXT NOT NULL DEFAULT 'draft',
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id),
    UNIQUE(volume_id, seg_no)
);

CREATE TABLE IF NOT EXISTS ingest_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key TEXT NOT NULL UNIQUE,
    operator_id INTEGER NOT NULL,
    volume_id INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    good_pages INTEGER NOT NULL DEFAULT 0,
    bad_pages INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    FOREIGN KEY(operator_id) REFERENCES operators(id),
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE TABLE IF NOT EXISTS ingest_page_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    page_index INTEGER NOT NULL,
    lsn INTEGER,
    verdict TEXT NOT NULL,
    error_code TEXT,
    preview_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY(job_id) REFERENCES ingest_jobs(id)
);

CREATE TABLE IF NOT EXISTS journal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    seg_no INTEGER NOT NULL,
    lsn INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE TABLE IF NOT EXISTS quarantine_rows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    page_index INTEGER NOT NULL,
    error_code TEXT NOT NULL,
    raw_hex TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

-- walseg-14 甲路径（hard_break）预算熔断台账：只记录闸门事件与计数，
-- 不保存任何超限页载荷（超限来页在入口即丢弃，不建缓冲草稿）。
CREATE TABLE IF NOT EXISTS budget_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    policy TEXT NOT NULL DEFAULT 'hard_break',
    used_before INTEGER NOT NULL DEFAULT 0,
    used_after INTEGER NOT NULL DEFAULT 0,
    quota_pages INTEGER NOT NULL DEFAULT 0,
    admit_pages INTEGER NOT NULL DEFAULT 0,
    discarded_pages INTEGER NOT NULL DEFAULT 0,
    operator_id INTEGER NOT NULL DEFAULT 0,
    source_name TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(volume_id) REFERENCES segment_volumes(id)
);

CREATE INDEX IF NOT EXISTS idx_budget_events_volume ON budget_events(volume_id, id);
"""

# 旧库（walseg-14 种子基线）增量迁移列：列名 -> 列定义。
VOLUME_MIGRATION_COLUMNS: list[tuple[str, str]] = [
    ("formal_pages", "INTEGER NOT NULL DEFAULT 0"),
    ("budget_policy", "TEXT NOT NULL DEFAULT 'hard_break'"),
    ("budget_state", "TEXT NOT NULL DEFAULT 'armed'"),
    ("tripped_at", "TEXT NOT NULL DEFAULT ''"),
    ("trip_reason", "TEXT NOT NULL DEFAULT ''"),
    ("discarded_pages", "INTEGER NOT NULL DEFAULT 0"),
    ("rejected_requests", "INTEGER NOT NULL DEFAULT 0"),
]
