import math
import random
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import sqlglot
from sqlglot import exp


def demo(path):
    rng = random.Random(42)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE customers(id INTEGER PRIMARY KEY,name TEXT,region TEXT);
        CREATE TABLE products(id INTEGER PRIMARY KEY,product TEXT,category TEXT,price INTEGER);
        CREATE TABLE orders(id INTEGER PRIMARY KEY,customer_id INTEGER REFERENCES customers,product_id INTEGER REFERENCES products,order_date TEXT,quantity INTEGER,revenue INTEGER);
        """)
        goods = [
            ("Studio Monitor", "Displays", 340),
            ("Air Laptop", "Computers", 950),
            ("Desk Lamp", "Office", 65),
            ("Mini PC", "Computers", 590),
            ("Mechanical Keyboard", "Accessories", 110),
            ("Travel Mouse", "Accessories", 40),
            ("Wide Monitor", "Displays", 450),
            ("Standing Desk", "Office", 280),
        ]
        db.executemany(
            "INSERT INTO products VALUES(?,?,?,?)",
            [(i + 1, *g) for i, g in enumerate(goods)],
        )
        db.executemany(
            "INSERT INTO customers VALUES(?,?,?)",
            [
                (i, f"Account {i:03}", rng.choice(["North", "South", "East", "West"]))
                for i in range(1, 121)
            ],
        )
        for i in range(1, 1601):
            month = rng.choices(
                range(1, 13), weights=[7, 8, 6, 11, 10, 14, 9, 12, 16, 14, 19, 22]
            )[0]
            p = rng.randrange(len(goods))
            q = rng.randint(1, 5)
            db.execute(
                "INSERT INTO orders VALUES(?,?,?,?,?,?)",
                (
                    i,
                    rng.randint(1, 120),
                    p + 1,
                    f"2025-{month:02}-{rng.randint(1, 28):02}",
                    q,
                    q * goods[p][2],
                ),
            )
        db.commit()


def quote(s):
    return '"' + s.replace('"', '""') + '"'


def snapshot(path, dsn, tables):
    import psycopg
    from psycopg import sql

    if not tables:
        raise ValueError("Set QP_TABLES to comma-separated public tables.")
    with (
        psycopg.connect(dsn, connect_timeout=6) as pg,
        closing(sqlite3.connect(path)) as db,
    ):
        pg.execute("SET TRANSACTION READ ONLY")
        pg.execute("SET LOCAL statement_timeout = '5s'")
        for name in tables:
            with pg.cursor(name="qp_cursor") as cur:
                cur.execute(
                    sql.SQL("SELECT * FROM {} LIMIT 50001").format(
                        sql.Identifier("public", name)
                    )
                )
                cols = [
                    quote(c.name)
                    + (
                        " NUMERIC"
                        if c.type_code in {20, 21, 23, 700, 701, 1700}
                        else " TEXT"
                    )
                    for c in cur.description
                ]
                db.execute(f"CREATE TABLE {quote(name)} ({','.join(cols)})")
                for i, row in enumerate(cur):
                    if i >= 50000:
                        raise ValueError("Snapshot exceeds 50,000 rows in " + name)
                    db.execute(
                        f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in cols)})",
                        [None if v is None else str(v) for v in row],
                    )
        db.commit()


def connection(path):
    db = sqlite3.connect(
        Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=1
    )
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2_000_000)
    db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
    return db


def schema(path):
    with closing(connection(path)) as db:
        names = [
            r[0]
            for r in db.execute(
                "SELECT name FROM pragma_table_list WHERE schema='main' AND type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            name: [
                dict(name=c[1], type=c[2], pk=bool(c[5]))
                for c in db.execute("SELECT * FROM pragma_table_info(?)", (name,))
            ]
            for name in names
        }


FUNCS = set(
    "count sum avg min max total round abs lower upper length coalesce ifnull nullif date time datetime julianday strftime substr substring trim replace like glob row_number rank dense_rank lag lead first_value last_value".split()
)


def validate(sql):
    if not sql.strip() or len(sql) > 12000:
        raise ValueError("Enter a query up to 12,000 characters.")
    try:
        trees = sqlglot.parse(sql, read="sqlite")
    except (sqlglot.errors.SqlglotError, RecursionError) as e:
        raise ValueError("SQL parsing failed. Check your syntax.") from e
    if (
        len(trees) != 1
        or not isinstance(trees[0], (exp.Select, exp.SetOperation))
        or trees[0].find(exp.DML, exp.DDL, exp.Into, exp.Command)
    ):
        raise ValueError("Only a single read-only SELECT or WITH query is supported.")


def execute(path, sql, limit=500, plan=False, timeout=3):
    validate(sql)
    start = time.monotonic()
    with closing(connection(path)) as db:
        names = set(schema(path))

        def auth(action, a, b, database, source):
            allowed = action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE)
            if action == sqlite3.SQLITE_READ:
                allowed = a in names and database in ("main", None)
            if action == sqlite3.SQLITE_FUNCTION:
                allowed = (b or "").lower() in FUNCS
            return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

        db.set_authorizer(auth)
        db.set_progress_handler(lambda: int(time.monotonic() - start > timeout), 1000)
        cur = db.execute(("EXPLAIN QUERY PLAN " if plan else "") + sql)
        rows = []
        size = 0
        truncated = False
        for row in cur:
            size += sum(len(v) if isinstance(v, (str, bytes)) else 16 for v in row)
            if len(rows) >= limit or size > 2_000_000:
                truncated = True
                break
            rows.append(
                [
                    f"[{len(v)} bytes]"
                    if isinstance(v, bytes)
                    else None
                    if isinstance(v, float) and not math.isfinite(v)
                    else str(v)
                    if isinstance(v, int) and abs(v) > 2**53 - 1
                    else v
                    for v in row
                ]
            )
        return dict(
            columns=[c[0] for c in cur.description],
            rows=rows,
            truncated=truncated,
            ms=round((time.monotonic() - start) * 1000, 2),
        )
