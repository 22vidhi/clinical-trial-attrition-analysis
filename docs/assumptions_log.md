# Assumptions log

Every judgement call made while building the pipeline. Raise these at the next check-in.

| ID | Date | Area | Assumption / decision | Why |
| --- | --- | --- | --- | --- |
| A-01 | Week 1 | Extraction | One JSON pull is used to build all three raw tables (trials, sites, participant flow) instead of a separate CSV pull plus a JSON pull. Studies are trimmed to the modules we need and saved as `data/raw/studies_raw.jsonl`. | Both pulls would use identical filters; one pull guarantees the tables join on `nct_id` and avoids CSV column-name differences. The CSV route (PRD Route B) remains the documented fallback. |
| A-02 | Week 1 | Extraction | The PRD filter `AREA[Phase](PHASE2 OR PHASE3)` also returns PHASE1/PHASE2 trials. They are removed in cleaning (C-05) as out of scope. | The API has no "exclude Phase 1" option in this expression. |
| A-03 | Week 1 | C-01 | Key fields are never dropped for nulls. `why_stopped` is also protected even though it is mostly null, because it is empty by design for trials that were not stopped and is needed for C-08. | Dropping it would make the termination classifier impossible. PRD says escalate rather than drop key fields. |
| A-04 | Week 1 | C-01 | `conditions` and `condition_mesh` are protected from the null-drop and removed from the final `trials` table after use. | They are the inputs to C-06/C-07; the cleaned values live in `trial_conditions`. |
| A-05 | Week 1 | C-02 | Month-only dates (`YYYY-MM`) are set to day 1 of the month. Counts are in `docs/cleaning_log.md`. | PRD rule C-02. |
| A-06 | Week 1 | C-06 | Conditions are split on `\|` (and `│`) only, not on commas. | The API already returns conditions as a list; commas appear inside single conditions such as "Diabetes Mellitus, Type 2" and splitting would break them. |
| A-07 | Week 1 | C-03/C-04 | Durations are calculated for every trial that has the dates, including ongoing trials whose completion date is only ESTIMATED. `completion_date_type` / `primary_completion_date_type` are kept so Week 2-3 analyses can filter to ACTUAL dates and to COMPLETED trials. | Keeps the table complete; analysis queries choose the right subset. |
| A-08 | Week 1 | C-04 | Median imputation uses the median of the same `phase_std` group, over all kept rows. Flags: `duration_imputed`, `enrollment_duration_imputed`. Imputed rows must be excluded from Week 3 tests. | PRD rule C-04. |
| A-09 | Week 1 | Scope | `status_in_scope` = 1 for COMPLETED, TERMINATED, SUSPENDED, WITHDRAWN, ACTIVE_NOT_RECRUITING, RECRUITING, ENROLLING_BY_INVITATION. NOT_YET_RECRUITING / UNKNOWN trials stay in the table with flag 0 so they can be excluded from duration analysis. | PRD section 4.1. |
| A-10 | Week 1 | C-07 | A trial's `therapeutic_area` is its most frequent non-Other condition area. Conditions the keywords miss fall back to the trial's MeSH terms, then to its title. The keyword dictionary is in `src/classify.py` and is meant to be improved after reviewing `unmapped_condition_examples` in `data/processed/cleaning_log.json`. | Needed to reach the >= 85% coverage target. |
| A-11 | Week 1 | C-08 | A stopped trial with no reason text is labelled "Other". Category priority: Safety > Efficacy/Futility > Enrollment/Accrual > Funding > Business/Strategic > Other. | A reason that mentions several causes must go to exactly one category. |
| A-12 | Week 1 | C-10 | Participant flow: STARTED of the first period and COMPLETED of the last period, each summed across arms. Rows with started = 0 or a rate outside 0-1 are dropped. | PRD rule C-10. |
| A-13 | Week 1 | Intervention type | `intervention_type` is the type of the first intervention listed. All types are kept in `intervention_types`. | The dashboard drill-down needs one value per trial. |

_Add the real query parameters, `totalCount` and download date to the README after the full pull._
