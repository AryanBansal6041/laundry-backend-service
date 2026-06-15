"""
DB Inspector — Async helper to print table contents from laundrotrack_test.

Usage (CLI):
    python tests/db_inspector.py users hotels
    python tests/db_inspector.py --all

Usage (import in tests):
    from tests.db_inspector import print_table, print_tables
    await print_table(engine, "users")
    await print_tables(engine, ["users", "hotels", "challans"])
"""

import argparse
import asyncio
import sys

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ALL_TABLES = [
    "users",
    "hotels",
    "agent_hotel_mappings",
    "departments",
    "items_master",
    "dept_item_config",
    "challans",
    "challan_items",
    "live_inventory_balance",
]


def _format_table(columns: list[str], rows: list[tuple]) -> str:
    if not rows:
        return "  (empty)\n"

    str_rows = []
    for row in rows:
        str_rows.append([str(v) if v is not None else "NULL" for v in row])

    widths = [len(c) for c in columns]
    for row in str_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    max_col_width = 40
    widths = [min(w, max_col_width) for w in widths]

    def _truncate(val: str, width: int) -> str:
        return val[:width - 1] + "…" if len(val) > width else val.ljust(width)

    header = " | ".join(_truncate(c, widths[i]) for i, c in enumerate(columns))
    sep = "-+-".join("-" * w for w in widths)
    lines = [f"  {header}", f"  {sep}"]
    for row in str_rows:
        line = " | ".join(_truncate(row[i], widths[i]) for i, _ in enumerate(columns))
        lines.append(f"  {line}")

    return "\n".join(lines) + "\n"


async def print_table(engine, table_name: str) -> None:
    async with engine.connect() as conn:
        result = await conn.execute(text(f"SELECT * FROM {table_name}"))
        rows = result.fetchall()
        columns = list(result.keys())

    print(f"\n{'='*60}")
    print(f"  TABLE: {table_name} ({len(rows)} rows)")
    print(f"{'='*60}")
    print(_format_table(columns, rows))


async def print_tables(engine, table_names: list[str]) -> None:
    for name in table_names:
        await print_table(engine, name)


def _get_test_db_url() -> str:
    sys.path.insert(0, ".")
    from app.core.config import settings
    return settings.DATABASE_URL.rsplit("/", 1)[0] + "/laundrotrack_test"


async def _main(table_names: list[str]) -> None:
    url = _get_test_db_url()
    engine = create_async_engine(url, echo=False)

    if not table_names:
        table_names = ALL_TABLES

    await print_tables(engine, table_names)
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect laundrotrack_test tables")
    parser.add_argument("tables", nargs="*", help="Table names to inspect")
    parser.add_argument("--all", action="store_true", help="Dump all known tables")
    args = parser.parse_args()

    tables = ALL_TABLES if args.all else args.tables
    asyncio.run(_main(tables))
