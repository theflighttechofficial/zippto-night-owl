"""Shared by the test files: a database with the build's table names, read from the saved files."""

from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def con():
    """The same table names the build uses, but read from the saved files."""
    c = duckdb.connect()
    load = (ROOT / "sql" / "00_load.sql").read_text(encoding="utf-8")
    c.execute(load.replace("'data/raw/", f"'{(ROOT / 'data/raw').as_posix()}/"))
    for name in ("orders_delivered", "order_margin", "store_nights", "refunds"):
        path = (ROOT / "data" / "clean" / f"{name}.parquet").as_posix()
        c.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    return c
