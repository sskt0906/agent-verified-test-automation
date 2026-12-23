"""SQLiteへの読み書きのみ。業務判断を持たない（04-technical-design.md 第4章）。

重複チェックと挿入は BEGIN IMMEDIATE の排他トランザクション内で行い、
同時作成でも重複予約が両方成立しないようにする（同 第6章）。
スキーマ作成と会議室投入は各操作の冒頭で冪等に行う。DBが使えない状態では
例外となり、上位で ERR-11 として扱われる（TV-23 の再現方法）。
"""
import sqlite3

ROOMS = [(1, "会議室A", 4), (2, "会議室B", 8), (3, "会議室C", 12)]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    booker_name TEXT NOT NULL,
    purpose TEXT,
    status TEXT NOT NULL CHECK (status IN ('reserved', 'cancelled')),
    created_at TEXT NOT NULL,
    cancelled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_reservations_date_room
    ON reservations(date, room_id);
"""


class OverlapError(Exception):
    pass


class Repository:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _ensure_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO rooms (id, name, capacity) VALUES (?, ?, ?)", ROOMS
        )

    def list_rooms(self) -> list[dict]:
        with self._connect() as conn:
            self._ensure_schema(conn)
            rows = conn.execute("SELECT id, name, capacity FROM rooms ORDER BY id").fetchall()
            return [dict(r) for r in rows]

    def room_exists(self, room_id: int) -> bool:
        with self._connect() as conn:
            self._ensure_schema(conn)
            row = conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone()
            return row is not None

    def list_reservations(self, date_str: str) -> list[dict]:
        with self._connect() as conn:
            self._ensure_schema(conn)
            rows = conn.execute(
                """
                SELECT r.*, rm.name AS room_name
                FROM reservations r JOIN rooms rm ON rm.id = r.room_id
                WHERE r.date = ?
                ORDER BY r.start_time ASC, rm.name ASC, r.id ASC
                """,
                (date_str,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_reservation(self, reservation_id: int) -> dict | None:
        with self._connect() as conn:
            self._ensure_schema(conn)
            row = conn.execute(
                """
                SELECT r.*, rm.name AS room_name
                FROM reservations r JOIN rooms rm ON rm.id = r.room_id
                WHERE r.id = ?
                """,
                (reservation_id,),
            ).fetchone()
            return dict(row) if row else None

    def create_reservation(self, values: dict, created_at: str) -> dict:
        """重複チェックと挿入を同一トランザクションで行う。重複時は OverlapError。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._ensure_schema(conn)
            conflict = conn.execute(
                """
                SELECT 1 FROM reservations
                WHERE room_id = ? AND date = ? AND status = 'reserved'
                  AND start_time < ? AND ? < end_time
                """,
                (values["room_id"], values["date"], values["end_time"], values["start_time"]),
            ).fetchone()
            if conflict:
                conn.rollback()
                raise OverlapError()
            cur = conn.execute(
                """
                INSERT INTO reservations
                    (room_id, date, start_time, end_time, booker_name, purpose, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'reserved', ?)
                """,
                (
                    values["room_id"], values["date"], values["start_time"],
                    values["end_time"], values["booker_name"], values["purpose"], created_at,
                ),
            )
            new_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()
        return self.get_reservation(new_id)

    def cancel_reservation(self, reservation_id: int, cancelled_at: str) -> bool:
        """状態が reserved の場合のみ更新する。同時操作で二重遷移しない。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            self._ensure_schema(conn)
            cur = conn.execute(
                """
                UPDATE reservations
                SET status = 'cancelled', cancelled_at = ?
                WHERE id = ? AND status = 'reserved'
                """,
                (cancelled_at, reservation_id),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            conn.close()
