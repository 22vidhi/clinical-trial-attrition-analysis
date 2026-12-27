# Cleaning log

_Generated automatically by `src/clean.py`; re-run the pipeline to refresh._

## Rows and columns

| Step | Rows |
| --- | ---: |
| Raw rows downloaded | 96,113 |
| Duplicate NCT IDs removed (C-09) | 0 |
| Phase unmatched, removed (C-05) | 0 |
| Phase out of scope (e.g. PHASE1/PHASE2), removed (C-05) | 13,784 |
| Start before 2010, removed | 0 |
| **Final clean trials** | **82,329** |

Columns: 29 raw -> 34 final (includes derived columns).

Duplicate NCT IDs remaining: **0**

## Columns dropped for > 40% nulls (C-01)

_No columns exceeded the 40% threshold._

Key fields kept despite > 40% nulls (never dropped; see assumptions log):

| Column | Null % |
| --- | ---: |
| why_stopped | 87.4 |

## Dates and durations (C-02, C-03)

- Month-only dates set to day 1: {'start_date': 25287, 'primary_completion_date': 29837, 'completion_date': 29506, 'first_submit_date': 0, 'last_update_post_date': 0}
- Invalid durations (negative or > 20 years) set to null: {'trial_duration_days': 62, 'enrollment_duration_days': 26}
- Rows with no start date: 0

## Median imputation within phase (C-04)

- Missing before imputation: {'trial_duration_days': 855, 'enrollment_duration_days': 58}
- Values imputed (flag columns = 1): {'trial_duration_days': 855, 'enrollment_duration_days': 58}
- Medians used (days): {'trial_duration_days': {'PHASE2': 990.0, 'PHASE2_3': 838.5, 'PHASE3': 914.0}, 'enrollment_duration_days': {'PHASE2': 757.0, 'PHASE2_3': 719.0, 'PHASE3': 756.0}}

## Phase standardisation (C-05)

- Final counts: {'PHASE2': 48078, 'PHASE3': 28479, 'PHASE2_3': 5772}
- Unmatched raw values (logged for review): []

## Therapeutic areas (C-07)

- Trials mapped to an area (not Other): **97.5%** (target >= 85%)
- Counts: {'Oncology': 29274, 'Infectious Disease': 8644, 'Neurology': 6334, 'Cardiovascular': 5149, 'Endocrine/Metabolic': 4398, 'Psychiatry': 4153, 'Immunology/Rheumatology': 3047, 'Gastroenterology/Hepatology': 3005, 'Dermatology': 2762, 'Respiratory': 2481, 'Other': 2052, 'Pain/Anesthesia': 1899, 'Musculoskeletal': 1764, 'Nephrology/Urology': 1718, 'Hematology': 1714, 'Ophthalmology': 1581, "Women's Health/Reproductive": 1442, 'ENT/Dental': 912}

## Stop reasons (C-08)

- Category counts: {'Other': 3571, 'Enrollment/Accrual': 3302, 'Business/Strategic': 1712, 'Safety': 1029, 'Efficacy/Futility': 884, 'Funding': 837}
- Stopped trials with no reason text: 935

## Participant flow (C-10)

- Trials with a flow table: 26,787; kept after filters (started > 0, 0 <= rate <= 1): 23,467

## Sites

- Site rows: 1,715,473 raw -> 1,589,580 kept (1,547,037 with coordinates)

## Output tables

| Table | Rows | Columns |
| --- | ---: | ---: |
| trials | 82,329 | 34 |
| trial_conditions | 140,978 | 3 |
| sites | 1,589,580 | 7 |
| participant_flow | 23,467 | 4 |
| termination_reasons | 11,335 | 3 |
