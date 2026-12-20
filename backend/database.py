"""Database abstraction layer supporting Firebase Cloud Firestore, Supabase PostgreSQL, and SQLite local fallback."""

import json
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

try:
    import firebase_admin
    from firebase_admin import credentials as firebase_credentials
    from firebase_admin import firestore as firebase_firestore
except ImportError:  # pragma: no cover
    firebase_admin = None
    firebase_credentials = None
    firebase_firestore = None


def _values_equal(left: Any, right: Any) -> bool:
    """Compare filter values consistently across SQLite ints and Firestore booleans."""
    if isinstance(left, bool) and isinstance(right, int):
        return int(left) == right
    if isinstance(left, int) and isinstance(right, bool):
        return left == int(right)
    return left == right


def _matches_filters(row: Dict[str, Any], filters: Optional[Dict[str, Any]]) -> bool:
    if not filters:
        return True
    return all(_values_equal(row.get(k), v) for k, v in filters.items())


class DatabaseManager:
    """Unified database manager with Firebase Firestore, Supabase, and SQLite fallback."""

    def __init__(self) -> None:
        self.db_mode = "sqlite"
        self.sqlite_path = Path(settings.SQLITE_DB_PATH)
        self.supabase: Optional[Client] = None
        self.firestore: Any = None
        self.firebase_project_id: Optional[str] = None
        self.db_error: Optional[str] = None

        if settings.DB_MODE == "firebase":
            self._init_firebase()
        elif (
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
            except Exception as exc:
                self.db_error = str(exc)
                self.db_mode = "sqlite"

        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    def _init_firebase(self) -> bool:
        """Initialize Firebase Admin SDK and Cloud Firestore client from env credentials."""
        if firebase_admin is None or firebase_firestore is None:
            self.db_error = "firebase-admin package is not installed."
            self.db_mode = "sqlite"
            return False

        try:
            cred = None
            project_id = settings.FIREBASE_PROJECT_ID or None

            if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
                info = json.loads(settings.FIREBASE_SERVICE_ACCOUNT_JSON)
                cred = firebase_credentials.Certificate(info)
                project_id = project_id or info.get("project_id")
            elif settings.FIREBASE_CREDENTIALS_PATH:
                cred_path = Path(settings.FIREBASE_CREDENTIALS_PATH)
                if not cred_path.is_absolute():
                    cred_path = (BASE_DIR / cred_path).resolve()
                if not cred_path.exists():
                    raise FileNotFoundError(f"Firebase credentials file not found: {cred_path}")
                cred = firebase_credentials.Certificate(str(cred_path))
                try:
                    info = json.loads(cred_path.read_text(encoding="utf-8"))
                    project_id = project_id or info.get("project_id")
                except Exception:
                    pass
            else:
                raise ValueError(
                    "FIREBASE_SERVICE_ACCOUNT_JSON or FIREBASE_CREDENTIALS_PATH must be configured when DB_MODE=firebase."
                )

            if not firebase_admin._apps:
                options = {"projectId": project_id} if project_id else None
                firebase_admin.initialize_app(cred, options=options)

            self.firestore = firebase_firestore.client()
            self.firebase_project_id = project_id
            self.db_mode = "firebase"
            self.db_error = None
            return True
        except Exception as exc:
            self.firestore = None
            self.db_error = str(exc)
            self.db_mode = "sqlite"
            return False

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
        """Initialize SQLite schema from database/schema.sql (Firestore collections are schemaless)."""
        if self.db_mode == "firebase" and self.firestore is not None:
            return
        schema_path = BASE_DIR / "database" / "schema.sql"
        sql_script = schema_path.read_text(encoding="utf-8")
        with self.connection() as conn:
            conn.executescript(sql_script)

    def _firestore_matching_snapshots(
        self, table: str, filters: Optional[Dict[str, Any]] = None
    ) -> List[Any]:
        col_ref = self.firestore.collection(table)
        if filters and list(filters.keys()) == ["id"]:
            snap = col_ref.document(str(int(filters["id"]))).get()
            return [snap] if snap.exists else []

        snapshots = list(col_ref.stream())
        if not filters:
            return snapshots
        return [s for s in snapshots if _matches_filters(s.to_dict() or {}, filters)]

    def _next_firestore_id(self, table: str) -> int:
        counter_ref = self.firestore.collection("_erx_counters").document(table)
        transaction = self.firestore.transaction()

        @firebase_firestore.transactional
        def _increment(tx, ref):
            snap = ref.get(transaction=tx)
            if snap.exists:
                current = int((snap.to_dict() or {}).get("seq", 0))
            else:
                existing_ids = [
                    int((d.to_dict() or {}).get("id", 0))
                    for d in self.firestore.collection(table).stream()
                    if str((d.to_dict() or {}).get("id", "")).isdigit()
                ]
                current = max(existing_ids) if existing_ids else 0
            next_val = current + 1
            tx.set(ref, {"seq": next_val})
            return next_val

        return int(_increment(transaction, counter_ref))

    def query_all(
        self,
        table: str,
        filters: Optional[Dict[str, Any]] = None,
        order_by: Optional[str] = None,
        desc: bool = False,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch matching rows from Firebase Firestore, Supabase, or SQLite."""
        if self.db_mode == "firebase" and self.firestore is not None:
            snaps = self._firestore_matching_snapshots(table, filters=filters)
            rows: List[Dict[str, Any]] = []
            for snap in snaps:
                doc_data = dict(snap.to_dict() or {})
                if "id" not in doc_data and str(snap.id).isdigit():
                    doc_data["id"] = int(snap.id)
                rows.append(doc_data)
            if order_by:
                rows.sort(
                    key=lambda r: (r.get(order_by) is None, r.get(order_by)),
                    reverse=desc,
                )
            if limit is not None:
                rows = rows[: int(limit)]
            return rows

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
        if self.db_mode == "firebase" and self.firestore is not None:
            row_id = int(data["id"]) if data.get("id") is not None else self._next_firestore_id(table)
            payload = {**data, "id": row_id}
            self.firestore.collection(table).document(str(row_id)).set(payload)
            return payload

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
        if self.db_mode == "firebase" and self.firestore is not None:
            snaps = self._firestore_matching_snapshots(table, filters=filters)
            for snap in snaps:
                snap.reference.update(updates)
            return len(snaps)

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
        if self.db_mode == "firebase" and self.firestore is not None:
            snaps = self._firestore_matching_snapshots(table, filters=filters)
            for snap in snaps:
                snap.reference.delete()
            return len(snaps)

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
        if self.db_mode == "firebase" and self.firestore is not None:
            return len(self._firestore_matching_snapshots(table, filters=filters))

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
