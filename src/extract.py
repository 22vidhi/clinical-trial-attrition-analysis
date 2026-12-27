"""Stage 1 - Extract: download Phase II/III trials from the ClinicalTrials.gov API v2.

What this module does
---------------------
1. Calls  https://clinicaltrials.gov/api/v2/studies  page by page (up to 1,000
   studies per page) and follows `nextPageToken` until there are no more pages.
2. Retries temporary failures (HTTP 429 / 5xx / network errors) with back-off.
3. Keeps only the parts of each study that the project needs (a "trimmed" study)
   and saves them, one JSON object per line, to data/raw/studies_raw.jsonl.
4. Flattens the trimmed studies into three raw CSV tables:
       data/raw/trials_raw.csv            one row per trial
       data/raw/sites_raw.csv             one row per trial x site (lat/long)
       data/raw/participant_flow_raw.csv  one row per trial with a flow table
5. Saves data/raw/extract_meta.json (query, totalCount, rows, download date).
   The evidence screenshot w1_api_totalcount.png is drawn from this file.

Run it:  python -m src.extract --max-records 10     (small test pull first!)
         python -m src.extract                       (full pull)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import pandas as pd
import requests

BASE_URL = "https://clinicaltrials.gov/api/v2/studies"

# Same filter as PRD section 6.2. NOTE: PHASE2 OR PHASE3 also matches
# PHASE1/PHASE2 trials; those are removed later in the cleaning step (C-05).
DEFAULT_QUERY = (
    "AREA[StudyType]INTERVENTIONAL AND AREA[Phase](PHASE2 OR PHASE3)"
    " AND AREA[StartDate]RANGE[2010-01-01, MAX]"
)

RETRY_STATUS = {429, 500, 502, 503, 504}


# --------------------------------------------------------------------------
# 1. Calling the API
# --------------------------------------------------------------------------
def build_params(query: str = DEFAULT_QUERY, page_size: int = 1000,
                 query_param: str = "query.term") -> dict:
    """Query parameters for the first page. `query_param` can be switched to
    'filter.advanced' if the API rejects the expression in 'query.term'."""
    return {query_param: query, "pageSize": page_size,
            "countTotal": "true", "format": "json"}


def get_page(session: requests.Session, params: dict, retries: int = 5,
             timeout: int = 60) -> dict:
    """GET one page; retry with exponential back-off on temporary errors."""
    for attempt in range(1, retries + 1):
        try:
            r = session.get(BASE_URL, params=params, timeout=timeout)
            if r.status_code in RETRY_STATUS:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()          # other 4xx (e.g. bad query) -> fail fast
            return r.json()
        except requests.HTTPError as err:
            code = err.response.status_code if err.response is not None else None
            if (code is not None and code not in RETRY_STATUS) or attempt == retries:
                raise
            wait = 2 ** attempt
            print(f"  attempt {attempt} failed ({err}); retrying in {wait}s")
            time.sleep(wait)
        except (requests.RequestException, ValueError) as err:
            if attempt == retries:
                raise
            wait = 2 ** attempt
            print(f"  attempt {attempt} failed ({err}); retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError("unreachable")


# --------------------------------------------------------------------------
# 2. Trimming and flattening one study
# --------------------------------------------------------------------------
def _g(d, *path, default=None):
    """Safe nested lookup: _g(study, 'a', 'b') -> study['a']['b'] or default."""
    for key in path:
        if not isinstance(d, dict):
            return default
        d = d.get(key)
        if d is None:
            return default
    return d


def trim_study(study: dict) -> dict:
    """Keep only the modules we use. Full studies with results are very large."""
    proto = study.get("protocolSection", {})
    keep = {k: proto.get(k, {}) for k in (
        "identificationModule", "statusModule", "designModule", "conditionsModule",
        "armsInterventionsModule", "sponsorCollaboratorsModule")}
    keep["contactsLocationsModule"] = {
        "locations": _g(proto, "contactsLocationsModule", "locations", default=[])}
    out = {"protocolSection": keep, "hasResults": bool(study.get("hasResults", False))}
    flow = _g(study, "resultsSection", "participantFlowModule")
    if flow:
        out["resultsSection"] = {"participantFlowModule": flow}
    browse = _g(study, "derivedSection", "conditionBrowseModule")
    if browse:
        out["derivedSection"] = {"conditionBrowseModule": {
            "meshes": browse.get("meshes", []), "ancestors": browse.get("ancestors", [])}}
    return out


def flatten_trial(s: dict) -> dict:
    """One trimmed study -> one flat dict (one row of trials_raw.csv)."""
    p = s.get("protocolSection", {})
    ident, status = p.get("identificationModule", {}), p.get("statusModule", {})
    design, spons = p.get("designModule", {}), p.get("sponsorCollaboratorsModule", {})
    interventions = _g(p, "armsInterventionsModule", "interventions", default=[]) or []
    itypes = [i.get("type") for i in interventions if i.get("type")]
    browse = _g(s, "derivedSection", "conditionBrowseModule", default={}) or {}
    mesh = [m.get("term") for m in (browse.get("meshes", []) + browse.get("ancestors", []))
            if m.get("term")]
    return {
        "nct_id": ident.get("nctId"),
        "brief_title": ident.get("briefTitle"),
        "official_title": ident.get("officialTitle"),
        "overall_status": status.get("overallStatus"),
        "why_stopped": status.get("whyStopped"),
        "start_date": _g(status, "startDateStruct", "date"),
        "start_date_type": _g(status, "startDateStruct", "type"),
        "primary_completion_date": _g(status, "primaryCompletionDateStruct", "date"),
        "primary_completion_date_type": _g(status, "primaryCompletionDateStruct", "type"),
        "completion_date": _g(status, "completionDateStruct", "date"),
        "completion_date_type": _g(status, "completionDateStruct", "type"),
        "first_submit_date": status.get("studyFirstSubmitDate"),
        "last_update_post_date": _g(status, "lastUpdatePostDateStruct", "date"),
        "study_type": design.get("studyType"),
        "phases": "|".join(design.get("phases", []) or []),
        "allocation": _g(design, "designInfo", "allocation"),
        "intervention_model": _g(design, "designInfo", "interventionModel"),
        "primary_purpose": _g(design, "designInfo", "primaryPurpose"),
        "masking": _g(design, "designInfo", "maskingInfo", "masking"),
        "enrollment": _g(design, "enrollmentInfo", "count"),
        "enrollment_type": _g(design, "enrollmentInfo", "type"),
        "conditions": "|".join(_g(p, "conditionsModule", "conditions", default=[]) or []),
        "condition_mesh": "|".join(dict.fromkeys(mesh)),
        "intervention_type": itypes[0] if itypes else None,   # first listed type
        "intervention_types": "|".join(dict.fromkeys(itypes)),
        "sponsor_name": _g(spons, "leadSponsor", "name"),
        "sponsor_class": _g(spons, "leadSponsor", "class"),
        "has_results": int(bool(s.get("hasResults", False))),
        "n_sites": len(_g(p, "contactsLocationsModule", "locations", default=[]) or []),
    }


def flatten_sites(s: dict) -> list[dict]:
    nct = _g(s, "protocolSection", "identificationModule", "nctId")
    rows = []
    for loc in _g(s, "protocolSection", "contactsLocationsModule", "locations", default=[]) or []:
        rows.append({
            "nct_id": nct, "facility": loc.get("facility"), "city": loc.get("city"),
            "state": loc.get("state"), "country": loc.get("country"),
            "latitude": _g(loc, "geoPoint", "lat"), "longitude": _g(loc, "geoPoint", "lon"),
        })
    return rows


def _to_int(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return 0


def flatten_flow(s: dict) -> dict | None:
    """Participant flow -> started / completed (rule C-10).

    started   = STARTED milestone of the FIRST period, summed across arms
    completed = COMPLETED milestone of the LAST period, summed across arms
    """
    periods = _g(s, "resultsSection", "participantFlowModule", "periods", default=[]) or []
    if not periods:
        return None

    def total(period, mtype):
        for m in period.get("milestones", []) or []:
            if m.get("type") == mtype:
                return sum(_to_int(a.get("numSubjects")) for a in m.get("achievements", []) or [])
        return None

    started, completed = total(periods[0], "STARTED"), total(periods[-1], "COMPLETED")
    if started is None or completed is None:
        return None
    nct = _g(s, "protocolSection", "identificationModule", "nctId")
    return {"nct_id": nct, "started": started, "completed": completed,
            "n_periods": len(periods)}


# --------------------------------------------------------------------------
# 3. The extraction loop
# --------------------------------------------------------------------------
def extract(raw_dir: str | Path = "data/raw", query: str = DEFAULT_QUERY,
            page_size: int = 1000, max_records: int | None = None,
            sleep_s: float = 1.0, query_param: str = "query.term",
            session: requests.Session | None = None) -> dict:
    """Download, trim, flatten and save. Returns the metadata dict."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    session = session or requests.Session()
    if max_records:
        page_size = min(page_size, max_records)
    params = build_params(query, page_size, query_param)
    logged_params = dict(params)

    trials, sites, flows = [], [], []
    total_count, token, pages = None, None, 0
    t0 = time.time()
    with open(raw_dir / "studies_raw.jsonl", "w", encoding="utf-8") as fh:
        while True:
            if token:
                params["pageToken"] = token
            data = get_page(session, params)
            if total_count is None:
                total_count = data.get("totalCount")
            for study in data.get("studies", []):
                t = trim_study(study)
                fh.write(json.dumps(t) + "\n")
                trials.append(flatten_trial(t))
                sites.extend(flatten_sites(t))
                f = flatten_flow(t)
                if f:
                    flows.append(f)
            pages += 1
            print(f"page {pages}: {len(trials):,} studies so far (totalCount={total_count})")
            token = data.get("nextPageToken")
            if not token or (max_records and len(trials) >= max_records):
                break
            time.sleep(sleep_s)             # be polite to a public service

    pd.DataFrame(trials).to_csv(raw_dir / "trials_raw.csv", index=False)
    pd.DataFrame(sites).to_csv(raw_dir / "sites_raw.csv", index=False)
    pd.DataFrame(flows).to_csv(raw_dir / "participant_flow_raw.csv", index=False)

    ids = [t["nct_id"] for t in trials]
    meta = {
        "api_url": BASE_URL,
        "query_params": logged_params,
        "totalCount": total_count,
        "pages_downloaded": pages,
        "records_downloaded": len(trials),
        "unique_nct_ids": len(set(ids)),
        "records_with_results": int(sum(t["has_results"] for t in trials)),
        "site_rows": len(sites),
        "participant_flow_rows": len(flows),
        "downloaded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.time() - t0, 1),
        "test_pull": bool(max_records),
    }
    (raw_dir / "extract_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw-dir", default="data/raw")
    ap.add_argument("--query", default=DEFAULT_QUERY)
    ap.add_argument("--query-param", default="query.term",
                    choices=["query.term", "filter.advanced"])
    ap.add_argument("--page-size", type=int, default=1000)
    ap.add_argument("--max-records", type=int, default=None,
                    help="stop after N studies (use 10 for the first test)")
    ap.add_argument("--sleep", type=float, default=1.0)
    a = ap.parse_args()
    extract(a.raw_dir, a.query, a.page_size, a.max_records, a.sleep, a.query_param)


if __name__ == "__main__":
    main()
