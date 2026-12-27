"""Offline tests: run with  pytest -q  (no internet needed)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from src import extract as ex                                    # noqa: E402
from src.classify import (classify_stop_reason, clean_condition,  # noqa: E402
                          map_therapeutic_area, split_conditions, standardize_phase)
from src.clean import parse_registry_date, run_cleaning          # noqa: E402
from src.evidence import make_evidence                           # noqa: E402
from synthetic import FakeSession, make_studies                  # noqa: E402


@pytest.mark.parametrize("raw,expected", [
    ("Phase 2", "PHASE2"), ("Phase II", "PHASE2"), ("phase-2", "PHASE2"), ("PHASE2", "PHASE2"),
    ("Phase 2/3", "PHASE2_3"), ("Phase II/III", "PHASE2_3"), ("PHASE2|PHASE3", "PHASE2_3"),
    ("Phase 3", "PHASE3"), ("Phase III", "PHASE3"), ("phase_3", "PHASE3"),
    ("PHASE1|PHASE2", "OUT_OF_SCOPE"), ("EARLY_PHASE1", "OUT_OF_SCOPE"), ("Phase IV", "OUT_OF_SCOPE"),
    ("NA", None), ("", None), (None, None)])
def test_phase(raw, expected):
    assert standardize_phase(raw) == expected


def test_conditions_and_areas():
    assert clean_condition("  Type-2 Diabetes, Mellitus! ") == "type 2 diabetes mellitus"
    assert split_conditions("Asthma|Cough | asthma") == ["asthma", "cough"]
    assert map_therapeutic_area("non small cell lung cancer") == "Oncology"
    assert map_therapeutic_area("covid 19") == "Infectious Disease"
    assert map_therapeutic_area("healthy volunteers") == "Other"


@pytest.mark.parametrize("text,cat", [
    ("Slow enrollment", "Enrollment/Accrual"), ("Lack of funding", "Funding"),
    ("Sponsor decision", "Business/Strategic"), ("Adverse events", "Safety"),
    ("Futility at interim analysis", "Efficacy/Futility"), ("PI left", "Other"), (None, "Other"),
    ("Funding withdrawn after safety concerns", "Safety")])
def test_stop_reason(text, cat):
    assert classify_stop_reason(text) == cat


def test_month_only_dates():
    d, n = parse_registry_date(pd.Series(["2020-03", "2020-03-15", None, "bad"]))
    assert n == 1 and d[0] == pd.Timestamp("2020-03-01") and d[1] == pd.Timestamp("2020-03-15")
    assert pd.isna(d[2]) and pd.isna(d[3])


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    base = tmp_path_factory.mktemp("proj")
    studies = make_studies(400)
    session = FakeSession(studies)
    meta = ex.extract(base / "raw", page_size=100, sleep_s=0, session=session)
    log = run_cleaning(base / "raw", base / "processed", base / "docs")
    return base, meta, log, session, studies


def test_extract_paginates_and_retries(run):
    base, meta, log, session, studies = run
    assert meta["records_downloaded"] == len(studies) == meta["totalCount"]
    assert meta["pages_downloaded"] == 5
    assert len(session.calls) == 6                       # 1 retry after the 503 + 5 pages
    assert (base / "raw" / "studies_raw.jsonl").exists()


def test_clean_rules(run):
    base, meta, log, *_ = run
    t = pd.read_csv(base / "processed" / "trials.csv")
    assert t["nct_id"].is_unique and log["duplicate_nct_ids_final"] == 0
    assert log["duplicates_removed"] == meta["records_downloaded"] - meta["unique_nct_ids"] > 0
    assert set(t["phase_std"]) <= {"PHASE2", "PHASE2_3", "PHASE3"}
    assert (pd.to_datetime(t["start_date"]).dt.year.dropna() >= 2010).all()
    assert t["duration_imputed"].isin([0, 1]).all() and t["duration_imputed"].sum() > 0
    assert (t["trial_duration_days"].dropna() >= 0).all()
    assert log["values_imputed"]["trial_duration_days"] == t["duration_imputed"].sum()
    # every imputed value equals the median of the REAL (non-imputed) values of its phase
    real_med = t[t["duration_imputed"] == 0].groupby("phase_std")["trial_duration_days"].median()
    imp = t[t["duration_imputed"] == 1]
    assert (imp["trial_duration_days"] == imp["phase_std"].map(real_med)).all()
    assert t["trial_duration_days"].isna().sum() == 0            # nothing left missing


def test_dedupe_keeps_latest(run):
    base, *_ = run
    t = pd.read_csv(base / "processed" / "trials.csv")
    row = t[t["nct_id"] == "NCT10000000"]
    if len(row):
        assert row.iloc[0]["last_update_post_date"] == "2026-01-01"


def test_other_tables(run):
    base, meta, log, *_ = run
    p = base / "processed"
    flow = pd.read_csv(p / "participant_flow.csv")
    assert ((flow["dropout_rate"] >= 0) & (flow["dropout_rate"] <= 1)).all() and (flow["started"] > 0).all()
    assert log["flow_rows_kept"] < log["flow_rows_raw"]          # bad rates were filtered
    rs = pd.read_csv(p / "termination_reasons.csv")
    assert set(rs["reason_category"]) <= {"Enrollment/Accrual", "Funding", "Business/Strategic",
                                          "Safety", "Efficacy/Futility", "Other"}
    sites = pd.read_csv(p / "sites.csv")
    assert sites["facility"].str.startswith(" ").sum() == 0       # whitespace stripped
    tc = pd.read_csv(p / "trial_conditions.csv")
    assert set(tc["nct_id"]) <= set(pd.read_csv(p / "trials.csv")["nct_id"])
    assert (base / "docs" / "data_dictionary.md").read_text().count("| nct_id |") >= 1


def test_protected_columns_not_dropped(run):
    base, *_ = run
    t = pd.read_csv(base / "processed" / "trials.csv")
    for col in ("nct_id", "overall_status", "phases", "start_date", "why_stopped"):
        assert col in t.columns


def test_evidence_images(run):
    base, *_ = run
    made = make_evidence(base / "raw", base / "processed", base / "evidence")
    assert len(made) == 4 and all(m.exists() and m.stat().st_size > 5000 for m in made)
