"""
Database connection and query utilities for local PostgreSQL.
Includes convenience helper methods for the application code.
"""
import json
import os
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Sequence, Union

import psycopg2
from psycopg2.extras import (
    Json,
    RealDictCursor,
    execute_values,
    register_default_json,
    register_default_jsonb,
)

register_default_json(loads=json.loads, globally=True)
register_default_jsonb(loads=json.loads, globally=True)

WhereValue = Union[Any, List[Any]]


class PostgresClient:
    """PostgreSQL client with simple table and search helpers."""

    def __init__(self) -> None:
        self.connection_params = {
            "host": os.getenv("POSTGRES_HOST", "localhost"),
            "port": os.getenv("POSTGRES_PORT", "5432"),
            "database": os.getenv("POSTGRES_DB", "crawl4ai_db"),
            "user": os.getenv("POSTGRES_USER", "crawl4ai"),
            "password": os.getenv("POSTGRES_PASSWORD", "crawl4ai_password"),
        }

    @contextmanager
    def get_cursor(self):
        """Get a database cursor with automatic cleanup."""
        conn = None
        cursor = None
        try:
            conn = psycopg2.connect(**self.connection_params)
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            yield cursor
            conn.commit()
        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    def execute(self, query: str, params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
        """Execute a query and return results (if any)."""
        with self.get_cursor() as cursor:
            cursor.execute(query, params)
            if cursor.description:
                return [dict(row) for row in cursor.fetchall()]
            return []

    def execute_values(self, query: str, rows: List[Sequence[Any]], template: Optional[str] = None) -> None:
        """Execute a query with multiple rows of data."""
        if not rows:
            return
        with self.get_cursor() as cursor:
            execute_values(cursor, query, rows, template=template)

    def insert(self, table: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a single row and return it."""
        columns = list(data.keys())
        placeholders = ", ".join(["%s"] * len(columns))
        query = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) RETURNING *"
        results = self.execute(query, tuple(data.values()))
        return results[0] if results else {}

    def select(
        self,
        table: str,
        columns: str = "*",
        where: Optional[Dict[str, Any]] = None,
        order_by: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Select rows from a table."""
        query = f"SELECT {columns} FROM {table}"
        params: List[Any] = []

        if where:
            conditions = []
            for key, value in where.items():
                conditions.append(f"{key} = %s")
                params.append(value)
            query += " WHERE " + " AND ".join(conditions)

        if order_by:
            query += f" ORDER BY {order_by}"

        if limit:
            query += " LIMIT %s"
            params.append(limit)

        return self.execute(query, tuple(params) if params else None)

    def delete(self, table: str, where: Dict[str, WhereValue]) -> None:
        """Delete rows from a table."""
        if not where:
            return

        conditions = []
        params: List[Any] = []
        for key, value in where.items():
            if isinstance(value, list):
                if not value:
                    return
                placeholders = ", ".join(["%s"] * len(value))
                conditions.append(f"{key} IN ({placeholders})")
                params.extend(value)
            else:
                conditions.append(f"{key} = %s")
                params.append(value)

        query = f"DELETE FROM {table} WHERE " + " AND ".join(conditions)
        self.execute(query, tuple(params))

    def update(self, table: str, data: Dict[str, Any], where: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Update rows in a table and return the updated rows."""
        if not data or not where:
            return []

        set_parts = []
        params: List[Any] = []
        for key, value in data.items():
            set_parts.append(f"{key} = %s")
            params.append(value)

        where_parts = []
        for key, value in where.items():
            where_parts.append(f"{key} = %s")
            params.append(value)

        query = f"UPDATE {table} SET {', '.join(set_parts)} WHERE {' AND '.join(where_parts)} RETURNING *"
        return self.execute(query, tuple(params))

    def vector_search(
        self,
        table: str,
        query_embedding: List[float],
        match_count: int = 10,
        source_filter: Optional[str] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform vector similarity search.

        Vector similarity search for a pgvector-backed table.
        """
        embedding_str = "[" + ",".join(map(str, query_embedding)) + "]"

        query = f"""
            SELECT
                id, url, chunk_number, content, metadata, source_id,
                1 - (embedding <=> %s::vector) as similarity
            FROM {table}
            WHERE 1=1
        """
        params: List[Any] = [embedding_str]

        if source_filter:
            query += " AND source_id = %s"
            params.append(source_filter)

        if metadata_filter:
            query += " AND metadata @> %s"
            params.append(Json(metadata_filter))

        query += """
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """
        params.extend([embedding_str, match_count])

        return self.execute(query, tuple(params))

    def vector_search_code_examples(
        self,
        query_embedding: List[float],
        match_count: int = 10,
        source_filter: Optional[str] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Vector search specifically for code examples table."""
        embedding_str = "[" + ",".join(map(str, query_embedding)) + "]"

        query = """
            SELECT
                id, url, chunk_number, content, summary, metadata, source_id,
                1 - (embedding <=> %s::vector) as similarity
            FROM code_examples
            WHERE 1=1
        """
        params: List[Any] = [embedding_str]

        if source_filter:
            query += " AND source_id = %s"
            params.append(source_filter)

        if metadata_filter:
            query += " AND metadata @> %s"
            params.append(Json(metadata_filter))

        query += """
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """
        params.extend([embedding_str, match_count])

        return self.execute(query, tuple(params))

    def keyword_search(
        self,
        table: str,
        columns: Union[str, List[str]],
        search_term: str,
        source_filter: Optional[str] = None,
        limit: int = 10,
        select_columns: str = "*",
    ) -> List[Dict[str, Any]]:
        """Keyword search using ILIKE across one or more columns."""
        pattern = f"%{search_term}%"
        params: List[Any] = []

        if isinstance(columns, str):
            conditions = f"{columns} ILIKE %s"
            params.append(pattern)
        else:
            conditions = " OR ".join([f"{column} ILIKE %s" for column in columns])
            params.extend([pattern] * len(columns))

        query = f"SELECT {select_columns} FROM {table} WHERE ({conditions})"

        if source_filter:
            query += " AND source_id = %s"
            params.append(source_filter)

        query += " LIMIT %s"
        params.append(limit)

        return self.execute(query, tuple(params))


def get_postgres_client() -> PostgresClient:
    """Factory function to create PostgreSQL client."""
    return PostgresClient()
