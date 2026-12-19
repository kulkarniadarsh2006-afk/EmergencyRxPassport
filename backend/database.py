"""Database abstraction layer supporting Supabase PostgreSQL and SQLite local fallback."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
from backend.config import BASE_DIR, settings

try:
    from supabase import Client, create_client
except ImportError:  # pragma: no cover
    Client = Any
    create_client = None


class DatabaseManager:
    """Unified database manager with SQLite fallback and optional Supabase support."""

    def __init__(self) -> None:
        self.db_mode = "sqlite"
        self.sqlite_path = Path(settings.SQLITE_DB_PATH)
        self.supabase: Optional[Client] = None

        if (
            settings.DB_MODE == "supabase"
            and settings.SUPABASE_URL
            and settings.SUPABASE_SERVICE_ROLE_KEY
            and create_client is not None
        ):
            try:
                self.supabase = create_client(
                    settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY
                )
                self.db_mode = "supabase"
            except Exception:
                self.db_mode = "sqlite"

        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    def get_sqlite_connection(self) -> sqlite3.Connection:
        """Open a configured SQLite connection with foreign keys enabled."""
        conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def connection(self):
        """Context manager for transactional SQLite operations."""
        conn = self.get_sqlite_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Initialize SQLite schema from database/schema.sql without inserting sample patients."""
        schema_path = BASE_DIR / "database" / "schema.sql"
        sql_script = schema_path.read_text(encoding="utf-8")
        with self.connection() as conn:
            conn.executescript(sql_script)

    def query_all(
        self, table: str, filters: Optional[Dict[str, Any]] = None, order_by: Optional[str] = None, desc: bool = False, limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Fetch matching rows from either Supabase or SQLite."""
        if self.db_mode == "supabase" and self.supabase is not None:
            q = self.supabase.table(table).select("*")
            if filters:
                for k, v in filters.items():
                    q = q.eq(k, v)
            if order_by:
                q = q.order(order_by, desc=desc)
            if limit:
                q = q.limit(limit)
            res = q.execute()
            return list(res.data or [])

        clauses = []
        params: List[Any] = []
        if filters:
            for k, v in filters.items():
                clauses.append(f"{k} = ?")
                params.append(v)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order_sql = f"ORDER BY {order_by} {'DESC' if desc else 'ASC'}" if order_by else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""
        sql = f"SELECT * FROM {table} {where_sql} {order_sql} {limit_sql}"
        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def query_one(self, table: str, filters: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Fetch a single row matching filters."""
        rows = self.query_all(table, filters=filters, limit=1)
        return rows[0] if rows else None

    def insert_row(self, table: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a row and return the inserted record."""
        if self.db_mode == "supabase" and self.supabase is not None:
            res = self.supabase.table(table).insert(data).execute()
            return (res.data or [{}])[0]

        cols = list(data.keys())
        placeholders = ", ".join(["?"] * len(cols))
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
        with self.connection() as conn:
            cur = conn.execute(sql, [data[c] for c in cols])
            row_id = cur.lastrowid
            row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
            return dict(row) if row else {"id": row_id, **data}

    def update_rows(self, table: str, filters: Dict[str, Any], updates: Dict[str, Any]) -> int:
        """Update matching rows and return affected row count."""
        if not updates:
            return 0
        if self.db_mode == "supabase" and self.supabase is not None:
            q = self.supabase.table(table).update(updates)
            for k, v in filters.items():
                q = q.eq(k, v)
            res = q.execute()
            return len(res.data or [])

        set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
        where_clause = " AND ".join([f"{k} = ?" for k in filters.keys()])
        params = list(updates.values()) + list(filters.values())
        sql = f"UPDATE {table} SET {set_clause} WHERE {where_clause}"
        with self.connection() as conn:
            cur = conn.execute(sql, params)
            return cur.rowcount

    def delete_rows(self, table: str, filters: Dict[str, Any]) -> int:
        """Delete matching rows and return deleted count."""
        if self.db_mode == "supabase" and self.supabase is not None:
            q = self.supabase.table(table).delete()
            for k, v in filters.items():
                q = q.eq(k, v)
            res = q.execute()
            return len(res.data or [])

        where_clause = " AND ".join([f"{k} = ?" for k in filters.keys()])
        sql = f"DELETE FROM {table} WHERE {where_clause}"
        with self.connection() as conn:
            cur = conn.execute(sql, list(filters.values()))
            return cur.rowcount

    def count_rows(self, table: str, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count rows in a table."""
        if self.db_mode == "supabase" and self.supabase is not None:
            q = self.supabase.table(table).select("id", count="exact")
            if filters:
                for k, v in filters.items():
                    q = q.eq(k, v)
            res = q.execute()
            return int(res.count or 0)

        clauses = []
        params: List[Any] = []
        if filters:
            for k, v in filters.items():
                clauses.append(f"{k} = ?")
                params.append(v)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT COUNT(*) AS cnt FROM {table} {where_sql}"
        with self.connection() as conn:
            row = conn.execute(sql, params).fetchone()
            return int(row["cnt"]) if row else 0


db = DatabaseManager()
