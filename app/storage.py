import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Iterator


class Storage:
    def __init__(self, db_path: str) -> None:
        self.db_path = Path(db_path)

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_at TEXT,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )

    def add_task(self, title: str, due_at: str | None = None) -> dict[str, Any]:
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO tasks (title, due_at, created_at) VALUES (?, ?, ?)",
                (title, due_at, now),
            )
            task_id = int(cursor.lastrowid)
        return self.get_task(task_id) or {"id": task_id, "title": title, "due_at": due_at, "done": 0, "created_at": now}

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list_tasks(self, today_only: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM tasks"
        params: tuple[str, str] | tuple[()] = ()
        if today_only:
            start = datetime.combine(date.today(), time.min).isoformat(timespec="minutes")
            end = datetime.combine(date.today(), time.max).isoformat(timespec="minutes")
            query += " WHERE due_at >= ? AND due_at <= ?"
            params = (start, end)
        query += " ORDER BY done ASC, due_at IS NULL ASC, due_at ASC, id DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def mark_done(self, task_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
        return cursor.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
