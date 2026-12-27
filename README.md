# Clinical Trial Optimization & Attrition Analysis

Pfizer R&D Advanced Data Analytics internship project. Uses public data from
**ClinicalTrials.gov** (U.S. National Library of Medicine) to study why Phase II/III
trials are delayed, stopped early, or lose participants.

> Status: **Week 1 (extraction and cleaning) built.** Weeks 2-4 (database and SQL,
> Excel statistics, dashboard) are still to come.

## Tool Path

| Decision | Choice |
| --- | --- |
| Database (Week 2) | SQLite _(edit if you choose PostgreSQL)_ |
| BI tool (Week 4) | Power BI _(edit if you choose Tableau)_ |

## Architecture

```
ClinicalTrials.gov API v2 -> Python (extract, clean, regex) -> SQLite/PostgreSQL + SQL
                                                                     |
              Power BI / Tableau  <-  Excel statistics (t-test)  <---+
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## How to run (Week 1)

| Step | Command | Output |
| --- | --- | --- |
| Tiny test pull (10 studies) | `python -m src.extract --max-records 10` | `data/raw/*` |
| Full pipeline in one command | `python -m src.pipeline` | raw files, 5 processed tables, docs, evidence images |
| Re-clean without downloading | `python -m src.pipeline --skip-extract` | `data/processed/*` |
| Offline unit tests | `pytest -q` | no internet needed |

Or run the notebooks in order: `notebooks/01_extract.ipynb`, then `notebooks/02_clean_transform.ipynb`.

If the API rejects the query, re-run with `--query-param filter.advanced`. If the API is
down, use the website CSV download (PRD Route B) and document the filters you used.

## Data pull record (fill in after the full pull)

| Item | Value |
| --- | --- |
| Query | `AREA[StudyType]INTERVENTIONAL AND AREA[Phase](PHASE2 OR PHASE3) AND AREA[StartDate]RANGE[2010-01-01, MAX]` |
| totalCount | _see `data/raw/extract_meta.json`_ |
| Unique NCT IDs downloaded | _see `data/raw/extract_meta.json`_ |
| Download date (UTC) | _see `data/raw/extract_meta.json`_ |

## Repository layout

```
src/            extract.py, clean.py, classify.py, evidence.py, pipeline.py
notebooks/      01_extract.ipynb, 02_clean_transform.ipynb  (03 in Week 2)
data/raw        downloaded files (not committed)       data/processed  5 clean tables
docs/           data_dictionary.md, cleaning_log.md, assumptions_log.md, evidence/
tests/          offline tests on fake API-shaped data
```

## Week 1 evidence (`docs/evidence/`)

- `w1_api_totalcount.png` - query parameters, totalCount, records downloaded
- `w1_cleaning_summary.png` - rows/columns before and after, drops, imputation, duplicates
- `w1_regex_examples.png` - raw to standardised phases and stop reasons
- `w1_ta_coverage.png` - % of trials mapped to a therapeutic area, top 10 areas

## Limitations

- Registry data is entered by sponsors and is inconsistent; classifiers are keyword-based and approximate.
- Dropout can only be measured for trials with posted results (a subset).
- Results describe associations only; they say nothing about drug safety or efficacy.

## Data source

ClinicalTrials.gov, U.S. National Library of Medicine, https://clinicaltrials.gov

## Tools & References

AI assistant (Claude) was used to help write and debug the pipeline code. Replace this line
with your own list of tools and references.
