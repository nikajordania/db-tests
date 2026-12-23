"""Runs a query, logs it like MyBatis and turns the rows into models. The SQL is in mapper/."""

import logging
import os
from contextlib import closing
from string.templatelib import Template

import psycopg2
from psycopg2.extras import RealDictCursor

from config.logging_client import emit

log = logging.getLogger("db")
MAX_ROWS = 20  # more rows are cut in the log, never in the result


def connect():
    return psycopg2.connect(os.environ["PERSONS_DB_URL"], user=os.environ["PERSONS_DB_USER"],
                            password=os.environ["PERSONS_DB_PASSWORD"], cursor_factory=RealDictCursor)


def run(query: Template, fetch: bool) -> list[dict] | int:
    """Rows of the query, or the number of changed rows. Every call is a new connection and its own transaction."""
    if not isinstance(query, Template):
        raise TypeError('The SQL must be a t-string: t"select ..."')
    level = os.environ.get("PERSONS_LOG_DB", "all")
    if level not in ("all", "query", "false"):
        raise ValueError(f"PERSONS_LOG_DB is {level!r}; use all, query or false")
    if level != "false":
        sql = " ".join("%s".join(query.strings).split())
        values = ", ".join(f"{value}({type(value).__name__})" for value in query.values)
        emit(log, f"==>  Preparing: {sql}\n==> Parameters: {values}")

    with closing(connect()) as connection:
        with connection, connection.cursor() as cursor:  # commits, or rolls back on an error
            # %s takes the place of each value; a % of the SQL itself is doubled for psycopg2
            cursor.execute("%s".join(part.replace("%", "%%") for part in query.strings), query.values)
            result = cursor.fetchall() if fetch else cursor.rowcount

    if level == "all":
        emit(log, describe(result) if fetch else f"<==    Updates: {result}")
    return result


def describe(rows: list[dict]) -> str:
    lines = [f"<==    Columns: {', '.join(rows[0])}"] if rows else []
    lines += [f"<==        Row: {', '.join(map(str, row.values()))}" for row in rows[:MAX_ROWS]]
    if len(rows) > MAX_ROWS:
        lines.append(f"... ({len(rows) - MAX_ROWS} more rows)")
    return "\n".join([*lines, f"<==      Total: {len(rows)}"])


def many[T](model: type[T], query: Template) -> list[T]:
    return [model(**row) for row in run(query, fetch=True)]


def one[T](model: type[T], query: Template) -> T | None:
    rows = many(model, query)
    if len(rows) > 1:
        raise ValueError(f"Expected one {model.__name__}, the query returned {len(rows)}")
    return rows[0] if rows else None


def execute(query: Template) -> int:
    """Runs an insert, update or delete and saves it. Returns the number of changed rows."""
    return run(query, fetch=False)
