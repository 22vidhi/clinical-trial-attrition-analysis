"""One-command pipeline (KR 1.5): raw download -> clean tables -> evidence images.

    python -m src.pipeline                 full run (needs internet)
    python -m src.pipeline --skip-extract  re-run cleaning on existing raw files
    python -m src.pipeline --max-records 10   tiny test pull
"""
import argparse

from .clean import run_cleaning
from .evidence import make_evidence
from .extract import DEFAULT_QUERY, extract


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-extract", action="store_true")
    ap.add_argument("--max-records", type=int, default=None)
    ap.add_argument("--query", default=DEFAULT_QUERY)
    ap.add_argument("--query-param", default="query.term", choices=["query.term", "filter.advanced"])
    a = ap.parse_args()
    if not a.skip_extract:
        extract(query=a.query, max_records=a.max_records, query_param=a.query_param)
    run_cleaning()
    make_evidence()


if __name__ == "__main__":
    main()
