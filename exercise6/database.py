"""Step 1: create/query the local SQLite database used by the workflow."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from config import DATABASE_PATH
from database_data import MOCK_DATA, TABLE_DEFINITIONS


def create_database(database_path: Path = DATABASE_PATH) -> None:
    """Create missing tables and seed missing mock rows without replacing the DB file."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database_path, timeout=30)) as connection:
        with connection:
            connection.execute("PRAGMA foreign_keys = ON")

            for table_name, create_statement in TABLE_DEFINITIONS.items():
                connection.execute(create_statement)

            for table_name, rows in MOCK_DATA.items():
                placeholders = ", ".join("?" for _ in rows[0])
                connection.executemany(
                    f"INSERT OR IGNORE INTO {table_name} VALUES ({placeholders})",
                    rows,
                )


def get_table_counts(database_path: Path = DATABASE_PATH) -> dict[str, int]:
    """Return the number of rows in each table."""
    with closing(sqlite3.connect(database_path, timeout=30)) as connection:
        return {
            table_name: connection.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            ).fetchone()[0]
            for table_name in TABLE_DEFINITIONS
        }


def get_database_schema(max_sample_values: int = 12) -> str:
    """Describe tables, columns, and the real values of short categorical columns for the LLM."""
    with closing(sqlite3.connect(DATABASE_PATH, timeout=30)) as connection:
        schema_lines = []
        for table_name in TABLE_DEFINITIONS:
            columns = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
            column_names = ", ".join(column[1] for column in columns)
            schema_lines.append(f"{table_name}({column_names})")

            for column in columns:
                column_name, column_type = column[1], column[2]
                if column_type != "TEXT" or column_name.endswith(("_id", "_date")):
                    continue
                values = [
                    row[0]
                    for row in connection.execute(
                        f"SELECT DISTINCT {column_name} FROM {table_name} LIMIT {max_sample_values + 1}"
                    ).fetchall()
                ]
                if len(values) <= max_sample_values:
                    schema_lines.append(f"  - {column_name} values: {', '.join(map(str, values))}")
    return "\n".join(schema_lines)
