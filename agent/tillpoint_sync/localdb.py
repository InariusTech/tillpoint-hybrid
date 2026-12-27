"""Helpers that work the same on MySQL (shop) and SQLite (tests)."""


def rows(conn, sql, params=()):
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    finally:
        cur.close()


def table_columns(conn, table):
    """Column names of a table, or an empty set if the table does not exist."""
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT * FROM {table} LIMIT 0")
        cols = {d[0] for d in cur.description}
        cur.fetchall()
        return cols
    except Exception:
        return set()
    finally:
        cur.close()


def execute(conn, sql, params=()):
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return cur.lastrowid
    finally:
        cur.close()
