"""Stage 2 - Clean & transform the raw files into 5 analysis-ready tables.

Reads  data/raw/{trials_raw,sites_raw,participant_flow_raw}.csv
Writes data/processed/{trials,trial_conditions,sites,participant_flow,termination_reasons}.csv
       docs/cleaning_log.md + data/processed/cleaning_log.json + docs/data_dictionary.md

Order of steps (rule IDs refer to PRD section 6.3):
    C-09  remove duplicate NCT IDs (keep most recently updated)
    C-05  standardise phases, keep PHASE2 / PHASE2_3 / PHASE3 started from 2010
    C-01  drop columns with > 40 % nulls (key fields are protected)
    C-02  parse dates (month-only -> day 1)
    C-03  derive durations, invalid -> null
    C-04  median imputation within phase + flag columns
    C-06  clean conditions        C-07  therapeutic areas
    C-08  stop-reason categories  C-10  dropout rate
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .classify import (IN_SCOPE_PHASES, OTHER_AREA, classify_stop_reason,
                       map_therapeutic_area, split_conditions, standardize_phase)

NULL_THRESHOLD = 0.40
MAX_DURATION_DAYS = 20 * 365.25            # C-03: longer than 20 years is invalid
STOPPED_STATUSES = ("TERMINATED", "SUSPENDED", "WITHDRAWN")
STATUS_IN_SCOPE = ("COMPLETED", "TERMINATED", "SUSPENDED", "WITHDRAWN",
                   "ACTIVE_NOT_RECRUITING", "RECRUITING", "ENROLLING_BY_INVITATION")

# Never dropped by C-01. why_stopped is empty by design for non-stopped trials,
# but is needed for C-08 (see assumptions_log A-03). conditions / condition_mesh
# are inputs to C-06/C-07 and are removed from the final trials table afterwards
# (they live on in trial_conditions) - see assumptions_log A-04.
PROTECTED_COLUMNS = {"nct_id", "overall_status", "phases", "start_date",
                     "primary_completion_date", "completion_date",
                     "why_stopped", "has_results", "brief_title",
                     "conditions", "condition_mesh"}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def read_raw(raw_dir: Path) -> dict[str, pd.DataFrame]:
    def rd(name):
        path = raw_dir / name
        if not path.exists() or path.stat().st_size == 0:
            return pd.DataFrame()
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    return {"trials": rd("trials_raw.csv"), "sites": rd("sites_raw.csv"),
            "flow": rd("participant_flow_raw.csv")}


def parse_registry_date(series: pd.Series) -> tuple[pd.Series, int]:
    """C-02. 'YYYY-MM-DD' stays; 'YYYY-MM' becomes the 1st of the month."""
    s = series.astype("object").where(series.notna(), None)
    s = pd.Series(s, index=series.index).astype("string").str.strip()
    month_only = s.str.fullmatch(r"\d{4}-\d{2}").fillna(False).astype(bool)
    s = s.where(~month_only, s + "-01")
    return pd.to_datetime(s, format="%Y-%m-%d", errors="coerce"), int(month_only.sum())


def impute_median_by_phase(df: pd.DataFrame, col: str, flag: str) -> int:
    """C-04. Fill missing `col` with the median of the same phase; flag the rows."""
    med = df.groupby("phase_std")[col].transform("median")
    filled = df[col].isna() & med.notna()
    df[flag] = filled.astype(int)
    df[col] = df[col].fillna(med)
    return int(filled.sum())


def trial_area(areas: list[str]) -> str:
    """One area per trial: most frequent non-Other area (first seen wins ties)."""
    real = [a for a in areas if a != OTHER_AREA]
    if not real:
        return OTHER_AREA
    counts = Counter(real)
    best = max(counts.values())
    return next(a for a in real if counts[a] == best)


# --------------------------------------------------------------------------
# main cleaning function
# --------------------------------------------------------------------------
def run_cleaning(raw_dir="data/raw", processed_dir="data/processed",
                 docs_dir="docs") -> dict:
    raw_dir, processed_dir, docs_dir = Path(raw_dir), Path(processed_dir), Path(docs_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    raw = read_raw(raw_dir)
    df = raw["trials"].copy()
    if df.empty:
        raise SystemExit(f"{raw_dir}/trials_raw.csv is missing or empty - run extract first")
    log: dict = {"rows_raw": len(df), "cols_raw": df.shape[1],
                 "unique_ids_raw": int(df["nct_id"].nunique())}

    # ---- C-09 de-duplicate on nct_id, keep most recently updated ---------
    df = (df.sort_values("last_update_post_date", ascending=False, na_position="last")
            .drop_duplicates("nct_id", keep="first").reset_index(drop=True))
    log["duplicates_removed"] = log["rows_raw"] - len(df)
    log["rows_after_dedupe"] = len(df)

    # ---- C-05 phase standardisation + scope filter -----------------------
    df["phase_std"] = df["phases"].map(standardize_phase)
    log["phase_value_counts_raw"] = df["phases"].fillna("<missing>").value_counts().head(20).to_dict()
    log["phase_unmatched_values"] = sorted(
        df.loc[df["phase_std"].isna(), "phases"].fillna("<missing>").unique().tolist())
    log["rows_phase_unmatched"] = int(df["phase_std"].isna().sum())
    log["rows_phase_out_of_scope"] = int((df["phase_std"] == "OUT_OF_SCOPE").sum())
    df = df[df["phase_std"].isin(IN_SCOPE_PHASES)]
    if "study_type" in df:                                   # defensive scope checks
        log["rows_not_interventional"] = int((df["study_type"].fillna("INTERVENTIONAL")
                                               != "INTERVENTIONAL").sum())
        df = df[df["study_type"].fillna("INTERVENTIONAL") == "INTERVENTIONAL"]
    start_year = pd.to_datetime(df["start_date"].astype("string").str[:4], format="%Y",
                                errors="coerce").dt.year
    log["rows_start_before_2010"] = int((start_year < 2010).sum())
    df = df[~(start_year < 2010)].copy()
    log["rows_after_scope"] = len(df)

    # ---- C-01 drop columns with > 40 % nulls -----------------------------
    null_pct = df.isna().mean().round(4)
    log["null_pct_before_drop"] = null_pct.sort_values(ascending=False).to_dict()
    high = null_pct[null_pct > NULL_THRESHOLD]
    to_drop = [c for c in high.index if c not in PROTECTED_COLUMNS]
    log["dropped_columns"] = [{"column": c, "null_pct": round(float(null_pct[c]) * 100, 1)}
                              for c in to_drop]
    log["protected_high_null_columns"] = [
        {"column": c, "null_pct": round(float(null_pct[c]) * 100, 1)}
        for c in high.index if c in PROTECTED_COLUMNS]
    df = df.drop(columns=to_drop)

    # ---- C-02 dates ------------------------------------------------------
    log["month_only_dates"] = {}
    for col in ("start_date", "primary_completion_date", "completion_date",
                "first_submit_date", "last_update_post_date"):
        if col in df:
            df[col], n = parse_registry_date(df[col])
            log["month_only_dates"][col] = n
    log["rows_missing_start_date"] = int(df["start_date"].isna().sum())

    # ---- C-03 durations --------------------------------------------------
    df["trial_duration_days"] = (df["completion_date"] - df["start_date"]).dt.days.astype(float)
    df["enrollment_duration_days"] = (df["primary_completion_date"] - df["start_date"]).dt.days.astype(float)
    log["invalid_durations_set_null"] = {}
    for col in ("trial_duration_days", "enrollment_duration_days"):
        bad = (df[col] < 0) | (df[col] > MAX_DURATION_DAYS)
        log["invalid_durations_set_null"][col] = int(bad.sum())
        df.loc[bad, col] = np.nan
    log["duration_missing_before_imputation"] = {
        c: int(df[c].isna().sum()) for c in ("trial_duration_days", "enrollment_duration_days")}

    # ---- C-04 median imputation within phase, with flags -----------------
    log["median_by_phase"] = {
        c: df.groupby("phase_std")[c].median().round(1).to_dict()
        for c in ("trial_duration_days", "enrollment_duration_days")}
    log["values_imputed"] = {
        "trial_duration_days": impute_median_by_phase(df, "trial_duration_days", "duration_imputed"),
        "enrollment_duration_days": impute_median_by_phase(
            df, "enrollment_duration_days", "enrollment_duration_imputed")}

    # numeric / flag columns
    if "enrollment" in df:
        df["enrollment"] = pd.to_numeric(df["enrollment"], errors="coerce")
    df["has_results"] = pd.to_numeric(df["has_results"], errors="coerce").fillna(0).astype(int)
    df["n_sites"] = pd.to_numeric(df.get("n_sites"), errors="coerce")
    df["status_in_scope"] = df["overall_status"].isin(STATUS_IN_SCOPE).astype(int)

    # ---- C-06 / C-07 conditions and therapeutic areas --------------------
    cond_rows = []
    for r in df[["nct_id", "conditions", "condition_mesh", "brief_title"]].itertuples(index=False):
        fallback = map_therapeutic_area(r.condition_mesh)       # MeSH terms next
        if fallback == OTHER_AREA:
            fallback = map_therapeutic_area(r.brief_title)      # then the title
        conds = split_conditions(r.conditions)
        for c in conds:
            area = map_therapeutic_area(c)
            cond_rows.append((r.nct_id, c, area if area != OTHER_AREA else fallback))
        if not conds:
            cond_rows.append((r.nct_id, None, fallback))
    conditions = pd.DataFrame(cond_rows, columns=["nct_id", "condition_clean", "therapeutic_area"])
    conditions = conditions.drop_duplicates()
    primary = conditions.groupby("nct_id")["therapeutic_area"].agg(lambda s: trial_area(list(s)))
    df["therapeutic_area"] = df["nct_id"].map(primary).fillna(OTHER_AREA)
    mapped_pct = round(100 * (df["therapeutic_area"] != OTHER_AREA).mean(), 1)
    log["ta_coverage_pct"] = mapped_pct
    log["ta_counts"] = df["therapeutic_area"].value_counts().to_dict()
    log["unmapped_condition_examples"] = (
        conditions.loc[conditions["therapeutic_area"] == OTHER_AREA, "condition_clean"]
        .dropna().value_counts().head(50).to_dict())

    # ---- C-08 termination reasons ----------------------------------------
    stopped = df[df["overall_status"].isin(STOPPED_STATUSES)]
    reasons = pd.DataFrame({
        "nct_id": stopped["nct_id"],
        "why_stopped_raw": stopped["why_stopped"],
        "reason_category": stopped["why_stopped"].map(classify_stop_reason)})
    log["stop_reason_counts"] = reasons["reason_category"].value_counts().to_dict()
    log["stopped_without_reason_text"] = int(reasons["why_stopped_raw"].isna().sum())

    # ---- C-10 participant flow -> dropout rate ---------------------------
    flow = raw["flow"].copy()
    log["flow_rows_raw"] = len(flow)
    if flow.empty:
        flow = pd.DataFrame(columns=["nct_id", "started", "completed", "dropout_rate"])
    else:
        flow["started"] = pd.to_numeric(flow["started"], errors="coerce")
        flow["completed"] = pd.to_numeric(flow["completed"], errors="coerce")
        flow = flow[flow["nct_id"].isin(df["nct_id"])].drop_duplicates("nct_id")
        flow = flow[flow["started"] > 0].copy()
        flow["dropout_rate"] = (1 - flow["completed"] / flow["started"]).round(4)
        flow = flow[(flow["dropout_rate"] >= 0) & (flow["dropout_rate"] <= 1)]
        flow = flow[["nct_id", "started", "completed", "dropout_rate"]]
    log["flow_rows_kept"] = len(flow)

    # ---- sites -----------------------------------------------------------
    sites = raw["sites"].copy()
    log["site_rows_raw"] = len(sites)
    if not sites.empty:
        for c in ("facility", "city", "state", "country"):
            sites[c] = sites[c].astype("string").str.strip()
        sites["latitude"] = pd.to_numeric(sites["latitude"], errors="coerce")
        sites["longitude"] = pd.to_numeric(sites["longitude"], errors="coerce")
        sites = sites[sites["nct_id"].isin(df["nct_id"])].drop_duplicates()
        sites = sites[sites["country"].notna()]
    log["site_rows_kept"] = len(sites)
    log["site_rows_with_coordinates"] = int(sites["latitude"].notna().sum()) if len(sites) else 0

    # ---- final trials table & save --------------------------------------
    drop_helper = [c for c in ("conditions", "condition_mesh") if c in df.columns]
    trials = df.drop(columns=drop_helper)
    log["rows_final"], log["cols_final"] = len(trials), trials.shape[1]
    log["duplicate_nct_ids_final"] = int(trials["nct_id"].duplicated().sum())
    log["phase_std_counts"] = trials["phase_std"].value_counts().to_dict()

    out = trials.copy()
    for c in out.select_dtypes("datetime").columns:
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    tables = {"trials": out, "trial_conditions": conditions, "sites": sites,
              "participant_flow": flow, "termination_reasons": reasons}
    for name, t in tables.items():
        t.to_csv(processed_dir / f"{name}.csv", index=False)
    log["tables"] = {n: {"rows": len(t), "cols": t.shape[1]} for n, t in tables.items()}

    (processed_dir / "cleaning_log.json").write_text(
        json.dumps(log, indent=2, default=str), encoding="utf-8")
    write_cleaning_log_md(log, docs_dir / "cleaning_log.md")
    write_data_dictionary(tables, log, docs_dir / "data_dictionary.md")
    print_summary(log)
    return log


# --------------------------------------------------------------------------
# documentation writers
# --------------------------------------------------------------------------
def print_summary(log: dict) -> None:
    print(f"rows: raw {log['rows_raw']:,} -> final {log['rows_final']:,} | "
          f"cols {log['cols_raw']} -> {log['cols_final']}")
    print(f"duplicates removed: {log['duplicates_removed']:,} | "
          f"values imputed: {log['values_imputed']}")
    print(f"therapeutic area mapped: {log['ta_coverage_pct']}% | "
          f"flow rows kept: {log['flow_rows_kept']:,}")


def write_cleaning_log_md(log: dict, path: Path) -> None:
    L = ["# Cleaning log", "",
         "_Generated automatically by `src/clean.py`; re-run the pipeline to refresh._", "",
         "## Rows and columns", "",
         "| Step | Rows |", "| --- | ---: |",
         f"| Raw rows downloaded | {log['rows_raw']:,} |",
         f"| Duplicate NCT IDs removed (C-09) | {log['duplicates_removed']:,} |",
         f"| Phase unmatched, removed (C-05) | {log['rows_phase_unmatched']:,} |",
         f"| Phase out of scope (e.g. PHASE1/PHASE2), removed (C-05) | {log['rows_phase_out_of_scope']:,} |",
         f"| Start before 2010, removed | {log['rows_start_before_2010']:,} |",
         f"| **Final clean trials** | **{log['rows_final']:,}** |", "",
         f"Columns: {log['cols_raw']} raw -> {log['cols_final']} final "
         "(includes derived columns).", "",
         f"Duplicate NCT IDs remaining: **{log['duplicate_nct_ids_final']}**", "",
         "## Columns dropped for > 40% nulls (C-01)", ""]
    if log["dropped_columns"]:
        L += ["| Column | Null % |", "| --- | ---: |"] + [
            f"| {d['column']} | {d['null_pct']} |" for d in log["dropped_columns"]]
    else:
        L.append("_No columns exceeded the 40% threshold._")
    if log["protected_high_null_columns"]:
        L += ["", "Key fields kept despite > 40% nulls (never dropped; see assumptions log):", "",
              "| Column | Null % |", "| --- | ---: |"] + [
            f"| {d['column']} | {d['null_pct']} |" for d in log["protected_high_null_columns"]]
    L += ["", "## Dates and durations (C-02, C-03)", "",
          f"- Month-only dates set to day 1: {log['month_only_dates']}",
          f"- Invalid durations (negative or > 20 years) set to null: {log['invalid_durations_set_null']}",
          f"- Rows with no start date: {log['rows_missing_start_date']:,}", "",
          "## Median imputation within phase (C-04)", "",
          f"- Missing before imputation: {log['duration_missing_before_imputation']}",
          f"- Values imputed (flag columns = 1): {log['values_imputed']}",
          f"- Medians used (days): {log['median_by_phase']}", "",
          "## Phase standardisation (C-05)", "",
          f"- Final counts: {log['phase_std_counts']}",
          f"- Unmatched raw values (logged for review): {log['phase_unmatched_values']}", "",
          "## Therapeutic areas (C-07)", "",
          f"- Trials mapped to an area (not Other): **{log['ta_coverage_pct']}%** (target >= 85%)",
          f"- Counts: {log['ta_counts']}", "",
          "## Stop reasons (C-08)", "", f"- Category counts: {log['stop_reason_counts']}",
          f"- Stopped trials with no reason text: {log['stopped_without_reason_text']:,}", "",
          "## Participant flow (C-10)", "",
          f"- Trials with a flow table: {log['flow_rows_raw']:,}; kept after filters "
          f"(started > 0, 0 <= rate <= 1): {log['flow_rows_kept']:,}", "",
          "## Sites", "",
          f"- Site rows: {log['site_rows_raw']:,} raw -> {log['site_rows_kept']:,} kept "
          f"({log['site_rows_with_coordinates']:,} with coordinates)", "",
          "## Output tables", "", "| Table | Rows | Columns |", "| --- | ---: | ---: |"]
    L += [f"| {n} | {v['rows']:,} | {v['cols']} |" for n, v in log["tables"].items()]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


COLUMN_DOC = {
    "nct_id": ("Registry", "Unique ClinicalTrials.gov identifier (primary key)"),
    "brief_title": ("Registry", "Short public title"),
    "official_title": ("Registry", "Full official title"),
    "overall_status": ("Registry", "Overall recruitment status (COMPLETED, TERMINATED, ...)"),
    "why_stopped": ("Registry", "Free-text reason a trial was stopped (stopped trials only)"),
    "start_date": ("Registry (parsed)", "Study start date; month-only dates set to day 1"),
    "start_date_type": ("Registry", "ACTUAL or ESTIMATED"),
    "primary_completion_date": ("Registry (parsed)", "Date of final data collection for the primary outcome"),
    "primary_completion_date_type": ("Registry", "ACTUAL or ESTIMATED"),
    "completion_date": ("Registry (parsed)", "Study completion date"),
    "completion_date_type": ("Registry", "ACTUAL or ESTIMATED (estimated = trial not finished yet)"),
    "first_submit_date": ("Registry (parsed)", "Date first submitted to the registry"),
    "last_update_post_date": ("Registry (parsed)", "Date of last registry update (used for de-duplication)"),
    "study_type": ("Registry", "INTERVENTIONAL (only value kept)"),
    "phases": ("Registry", "Raw phase list, '|' separated"),
    "phase_std": ("Derived (regex)", "PHASE2, PHASE2_3 or PHASE3"),
    "allocation": ("Registry", "RANDOMIZED / NON_RANDOMIZED"),
    "intervention_model": ("Registry", "Parallel, crossover, single group, ..."),
    "primary_purpose": ("Registry", "Treatment, prevention, ..."),
    "masking": ("Registry", "NONE / SINGLE / DOUBLE / ..."),
    "enrollment": ("Registry", "Actual or anticipated number of participants"),
    "enrollment_type": ("Registry", "ACTUAL or ESTIMATED"),
    "intervention_type": ("Registry", "Type of the first listed intervention (DRUG, BIOLOGICAL, ...)"),
    "intervention_types": ("Registry", "All distinct intervention types, '|' separated"),
    "sponsor_name": ("Registry", "Lead sponsor name"),
    "sponsor_class": ("Registry", "INDUSTRY, NIH, OTHER, ..."),
    "has_results": ("Registry", "1 if results are posted on the registry"),
    "n_sites": ("Registry", "Number of listed sites"),
    "trial_duration_days": ("Derived", "completion_date - start_date in days; invalid -> null; may be median-imputed"),
    "enrollment_duration_days": ("Derived", "primary_completion_date - start_date in days; invalid -> null; may be median-imputed"),
    "duration_imputed": ("Derived", "1 if trial_duration_days was median-imputed (EXCLUDE from Week 3 tests)"),
    "enrollment_duration_imputed": ("Derived", "1 if enrollment_duration_days was median-imputed"),
    "status_in_scope": ("Derived", "1 if status is in the PRD analysis list; 0 for NOT_YET_RECRUITING / UNKNOWN etc."),
    "therapeutic_area": ("Derived (keyword map)", "Primary area for the trial, e.g. Oncology, Cardiovascular"),
    "condition_clean": ("Derived (regex)", "Lower-cased condition without punctuation"),
    "facility": ("Registry", "Site name"), "city": ("Registry", "Site city"),
    "state": ("Registry", "Site state / region"), "country": ("Registry", "Site country"),
    "latitude": ("Registry", "Site latitude"), "longitude": ("Registry", "Site longitude"),
    "started": ("Registry results", "Participants who started (first period, summed over arms)"),
    "completed": ("Registry results", "Participants who completed (last period, summed over arms)"),
    "dropout_rate": ("Derived", "1 - completed / started (0 to 1)"),
    "why_stopped_raw": ("Registry", "Original stop-reason text"),
    "reason_category": ("Derived (regex)", "Enrollment/Accrual, Funding, Business/Strategic, Safety, Efficacy/Futility or Other"),
}
TABLE_GRAIN = {"trials": "one row per trial", "trial_conditions": "trial x condition",
               "sites": "trial x site", "participant_flow": "trial (results subset)",
               "termination_reasons": "stopped trial"}


def _type(dtype) -> str:
    s = str(dtype)
    if "int" in s:
        return "INTEGER"
    if "float" in s:
        return "REAL"
    return "TEXT"


def write_data_dictionary(tables: dict, log: dict, path: Path) -> None:
    L = ["# Data dictionary", "",
         "_Generated by `src/clean.py` from the actual processed tables. Source: "
         "ClinicalTrials.gov (U.S. National Library of Medicine)._", ""]
    for name, t in tables.items():
        L += [f"## `{name}`  ({TABLE_GRAIN[name]}; {len(t):,} rows)", "",
              "| Column | Type | Source | Description |", "| --- | --- | --- | --- |"]
        for col in t.columns:
            src, desc = COLUMN_DOC.get(col, ("-", "(add description)"))
            L.append(f"| {col} | {_type(t[col].dtype)} | {src} | {desc} |")
        L.append("")
    L += ["## Columns dropped (C-01, > 40% nulls)", ""]
    if log["dropped_columns"]:
        L += ["| Column | Null % |", "| --- | ---: |"] + [
            f"| {d['column']} | {d['null_pct']} |" for d in log["dropped_columns"]]
    else:
        L.append("None.")
    L += ["", "See `docs/cleaning_log.md` for rows in/out, imputation counts and regex results.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean raw ClinicalTrials.gov files")
    ap.add_argument("--raw-dir", default="data/raw")
    ap.add_argument("--processed-dir", default="data/processed")
    ap.add_argument("--docs-dir", default="docs")
    a = ap.parse_args()
    run_cleaning(a.raw_dir, a.processed_dir, a.docs_dir)


if __name__ == "__main__":
    main()
