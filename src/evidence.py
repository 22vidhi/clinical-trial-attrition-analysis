"""Draw the four Week 1 evidence images (PRD section A8) from the REAL pipeline outputs.

Reads  data/raw/extract_meta.json, data/processed/cleaning_log.json and the processed tables.
Writes docs/evidence/w1_api_totalcount.png, w1_cleaning_summary.png,
       w1_regex_examples.png, w1_ta_coverage.png

Nothing is typed in by hand: every number comes from files the pipeline wrote,
so the images only make sense after a real run.
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .classify import classify_stop_reason, standardize_phase

VARIANT_TESTS = ["Phase 2", "Phase II", "phase-2", "PHASE2", "Phase 2/3", "Phase II/III",
                 "Phase III", "phase_3", "PHASE1|PHASE2", "NA"]


def _text_image(title: str, lines: list[str], path: Path, width=11) -> None:
    height = max(3, 0.32 * (len(lines) + 3))
    fig, ax = plt.subplots(figsize=(width, height))
    ax.axis("off")
    ax.text(0, 1, title, fontsize=14, fontweight="bold", va="top", transform=ax.transAxes)
    ax.text(0, 0.93 - 0.2 / height, "\n".join(lines), fontsize=10, va="top",
            family="monospace", transform=ax.transAxes)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_evidence(raw_dir="data/raw", processed_dir="data/processed",
                  out_dir="docs/evidence") -> list[Path]:
    raw_dir, processed_dir, out_dir = Path(raw_dir), Path(processed_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = json.loads((raw_dir / "extract_meta.json").read_text())
    log = json.loads((processed_dir / "cleaning_log.json").read_text())
    made = []

    # 1. API pull confirmation ---------------------------------------------
    params = meta["query_params"]
    lines = ["Query parameters:"]
    for k, v in params.items():
        for i, chunk in enumerate(textwrap.wrap(str(v), 95) or [""]):
            lines.append(f"  {k if i == 0 else '':<14}= {chunk}")
    ok = meta["unique_nct_ids"] >= 10_000
    lines += ["", f"totalCount reported by API : {meta['totalCount']}",
              f"Records downloaded         : {meta['records_downloaded']:,}",
              f"Unique NCT IDs             : {meta['unique_nct_ids']:,}   "
              f"({'>= 10,000 OK' if ok else 'BELOW 10,000 TARGET'})",
              f"Records with posted results: {meta['records_with_results']:,}",
              f"Pages downloaded           : {meta['pages_downloaded']}",
              f"Download date (UTC)        : {meta['downloaded_at_utc']}",
              f"Source                     : {meta['api_url']}"]
    if meta.get("test_pull"):
        lines.append("\nNOTE: this was a small TEST pull (--max-records). Re-run the full pull.")
    p = out_dir / "w1_api_totalcount.png"
    _text_image("Week 1 - API pull confirmation", lines, p)
    made.append(p)

    # 2. Cleaning summary --------------------------------------------------
    drops = log["dropped_columns"]
    lines = [f"Rows    : {log['rows_raw']:,} raw  ->  {log['rows_final']:,} clean",
             f"Columns : {log['cols_raw']} raw  ->  {log['cols_final']} clean (incl. derived)",
             "",
             f"Duplicates removed (C-09)             : {log['duplicates_removed']:,}",
             f"Rows removed, phase out of scope      : {log['rows_phase_out_of_scope']:,}",
             f"Rows removed, phase unmatched         : {log['rows_phase_unmatched']:,}",
             f"Rows removed, start before 2010       : {log['rows_start_before_2010']:,}",
             f"Duplicate NCT IDs remaining           : {log['duplicate_nct_ids_final']}",
             "",
             f"Columns dropped for > 40% nulls (C-01): {len(drops)}"]
    lines += [f"   - {d['column']}  ({d['null_pct']}% null)" for d in drops[:12]] or ["   (none)"]
    lines += ["", "Values median-imputed within phase (C-04):"]
    lines += [f"   - {k}: {v:,}" for k, v in log["values_imputed"].items()]
    lines += [f"Invalid durations set to null (C-03): {log['invalid_durations_set_null']}"]
    p = out_dir / "w1_cleaning_summary.png"
    _text_image("Week 1 - Before / after cleaning summary", lines, p)
    made.append(p)

    # 3. Regex examples ----------------------------------------------------
    trials = pd.read_csv(processed_dir / "trials.csv", dtype=str)
    reasons = pd.read_csv(processed_dir / "termination_reasons.csv", dtype=str)
    lines = ["PHASES  (real raw value in data -> standardised)"]
    real = trials.drop_duplicates("phases")[["phases", "phase_std"]].head(6)
    lines += [f"  {r.phases!r:<28} -> {r.phase_std}" for r in real.itertuples()]
    lines += ["", "PHASES  (variant spellings run through standardize_phase)"]
    lines += [f"  {v!r:<28} -> {standardize_phase(v)}" for v in VARIANT_TESTS]
    lines += ["", "STOP REASONS  (raw text -> category)"]
    shown = set()
    for r in reasons.dropna(subset=["why_stopped_raw"]).itertuples():
        if r.reason_category not in shown:
            shown.add(r.reason_category)
            txt = textwrap.shorten(r.why_stopped_raw, 55, placeholder="...")
            lines.append(f"  {txt!r:<60} -> {classify_stop_reason(r.why_stopped_raw)}")
    p = out_dir / "w1_regex_examples.png"
    _text_image("Week 1 - Regex validation (raw -> standardised)", lines, p)
    made.append(p)

    # 4. Therapeutic-area coverage ----------------------------------------
    counts = pd.Series(log["ta_counts"]).drop("Other", errors="ignore").sort_values(ascending=False).head(10)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.barh(counts.index[::-1], counts.values[::-1], color="#2a6f97")
    for i, v in enumerate(counts.values[::-1]):
        ax.text(v, i, f" {v:,}", va="center", fontsize=9)
    ax.set_xlabel("Number of trials")
    ax.set_title(f"Therapeutic-area coverage: {log['ta_coverage_pct']}% of trials mapped "
                 f"(target >= 85%)\nTop 10 areas by trial count (n = {log['rows_final']:,})")
    ax.spines[["top", "right"]].set_visible(False)
    p = out_dir / "w1_ta_coverage.png"
    fig.savefig(p, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    made.append(p)
    print("evidence written:", *[str(m) for m in made], sep="\n  ")
    return made


if __name__ == "__main__":
    make_evidence()
