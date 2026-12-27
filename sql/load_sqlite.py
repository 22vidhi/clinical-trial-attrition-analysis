from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3

import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data"
DATABASE = DATA / "trials.db"
TABLES = ("trials", "trial_conditions", "sites", "participant_flow", "termination_reasons")


def load_or_verify(path, build=False):
    uri = path.resolve().as_uri() + ("?mode=rwc" if build else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for table in TABLES:
            csv_path = DATA / "processed" / f"{table}.csv"
            expected = 0
            for batch in pd.read_csv(csv_path, chunksize=50_000, dtype={"nct_id": "string"}):
                expected += len(batch)
                if build:
                    batch.to_sql(table, db, if_exists="append", index=False)

            actual = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if actual != expected:
                raise ValueError(f"{table}: SQLite has {actual:,} rows, CSV has {expected:,}")
            if build:
                db.execute(f'CREATE INDEX "idx_{table}_nct_id" ON "{table}" (nct_id)')
            print(f"{table}: {actual:,} rows matched")

        if build:
            db.commit()


def main():
    if DATABASE.exists():
        load_or_verify(DATABASE)
        print(f"Verified {DATABASE}")
        return

    with TemporaryDirectory(dir=DATA) as temp:
        staged = Path(temp) / DATABASE.name
        load_or_verify(staged, build=True)
        staged.rename(DATABASE)
    print(f"Built {DATABASE}")


if __name__ == "__main__":
    main()
