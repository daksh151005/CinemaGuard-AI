"""
CinemaGuard AI — SQLite Persistent Database Subsystem
Guarantees event persistence across system restarts with automated schema migrations.
"""

import datetime
import logging
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional

try:
    from ..config.loader import get_config
except (ImportError, ValueError):
    try:
        from config.loader import get_config
    except ImportError:
        from CinemaGuardAI.config.loader import get_config

logger = logging.getLogger("cinemaguard.database")


class DatabaseManager:
    """Thread-safe SQLite manager for events, detections, logs, and configuration."""

    _instance: Optional["DatabaseManager"] = None
    _init_lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._init_lock:
            if cls._instance is None:
                cls._instance = super(DatabaseManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, db_path: Optional[str] = None):
        cfg = get_config()
        self.cfg = cfg
        if db_path is None:
            db_rel = cfg.get("database.db_path", "cinemaguard.db")
            db_path = cfg.resolve_path(db_rel)

        abs_path = os.path.abspath(db_path)
        if getattr(self, "_initialized", False) and getattr(self, "db_path", None) == abs_path:
            return

        self.db_path = abs_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._lock = threading.Lock()

        self._migrate()
        self._initialized = True

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _migrate(self) -> None:
        """Applies schema migrations ensuring all required tables and indices exist."""
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            # 1. Schema versioning table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
            """)

            # 2. Events table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    timestamp TEXT NOT NULL,
                    seat TEXT NOT NULL,
                    device TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    evidence_path TEXT,
                    model_version TEXT,
                    is_test INTEGER NOT NULL DEFAULT 0,
                    ir_confirmed INTEGER NOT NULL DEFAULT 0
                )
            """)

            # Ensure ir_confirmed column exists if upgraded from earlier schema
            try:
                cursor.execute("ALTER TABLE events ADD COLUMN ir_confirmed INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass

            # 3. Detections table (granular bounding box telemetry)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS detections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT,
                    track_id INTEGER,
                    timestamp TEXT NOT NULL,
                    class_name TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    x1 INTEGER,
                    y1 INTEGER,
                    x2 INTEGER,
                    y2 INTEGER
                )
            """)

            # 4. System audit logs
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    module TEXT NOT NULL,
                    message TEXT NOT NULL
                )
            """)

            # 5. Configuration store
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS configuration (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

            # Create indices for quick queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_seat ON events(seat)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_detections_event_id ON detections(event_id)")

            conn.commit()
            logger.info(f"Database migrated and verified at {self.db_path}")

    def insert_event(
        self,
        event_id: str,
        seat: str,
        device: str,
        confidence: float,
        evidence_path: Optional[str] = None,
        model_version: str = "1.0",
        is_test: bool = False,
        status: str = "ACTIVE",
        ir_confirmed: bool = False
    ) -> int:
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO events (event_id, timestamp, seat, device, confidence, status, evidence_path, model_version, is_test, ir_confirmed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (event_id, now_str, seat, device, float(confidence), status, evidence_path, model_version, 1 if is_test else 0, 1 if ir_confirmed else 0))
            conn.commit()
            return cursor.lastrowid

    def insert_detection(
        self,
        event_id: Optional[str],
        track_id: Optional[int],
        timestamp: float,
        class_name: str,
        confidence: float,
        bbox: List[int]
    ) -> int:
        ts_str = datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
        x1, y1, x2, y2 = bbox
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO detections (event_id, track_id, timestamp, class_name, confidence, x1, y1, x2, y2)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (event_id, track_id, ts_str, class_name, float(confidence), int(x1), int(y1), int(x2), int(y2)))
            conn.commit()
            return cursor.lastrowid

    def get_events(self, limit: int = 50, offset: int = 0) -> List[Dict]:
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM events ORDER BY timestamp DESC LIMIT ? OFFSET ?
            """, (limit, offset))
            rows = cursor.fetchall()
            return [dict(r) for r in rows]

    def get_event_by_id(self, event_id: str) -> Optional[Dict]:
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def update_event_status(self, event_id: str, new_status: str) -> bool:
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE events SET status = ? WHERE event_id = ?", (new_status, event_id))
            conn.commit()
            return cursor.rowcount > 0

    def get_event_count(self) -> int:
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM events")
            return cursor.fetchone()[0]

    def get_max_event_id_number(self) -> int:
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT event_id FROM events ORDER BY id DESC")
            rows = cursor.fetchall()
            max_num = 0
            for r in rows:
                if r and r[0] and r[0].startswith("CG-"):
                    try:
                        num = int(r[0].replace("CG-", ""))
                        if num > max_num:
                            max_num = num
                    except ValueError:
                        pass
            return max_num


def get_db(db_path: Optional[str] = None) -> DatabaseManager:
    return DatabaseManager(db_path)
