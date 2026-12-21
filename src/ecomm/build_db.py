"""Load raw CSVs into DuckDB and apply the staging layer.

Usage: python -m ecomm.build_db
"""

import duckdb

from ecomm.config import DB_PATH, RAW_DIR, RAW_TABLES, SQL_DIR


def build() -> None:
    missing = [f for f in RAW_TABLES.values() if not (RAW_DIR / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing raw files in {RAW_DIR}: {missing}. See data/README.md.")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    for table, fname in RAW_TABLES.items():
        path = (RAW_DIR / fname).as_posix()
        con.execute(
            f"CREATE TABLE raw_{table} AS "
            f"SELECT * FROM read_csv('{path}', header=true, sample_size=-1)"
        )
    for script in sorted(SQL_DIR.glob("*.sql")):
        con.execute(script.read_text())
    con.close()
    print(f"Built {DB_PATH}")


if __name__ == "__main__":
    build()
