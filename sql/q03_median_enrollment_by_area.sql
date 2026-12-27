-- What is the median enrollment duration for completed trials by therapeutic area?
WITH ranked AS (
    SELECT
        therapeutic_area,
        enrollment_duration_days AS days,
        ROW_NUMBER() OVER (
            PARTITION BY therapeutic_area ORDER BY enrollment_duration_days
        ) AS row_num,
        COUNT(*) OVER (PARTITION BY therapeutic_area) AS trial_count
    FROM trials
    WHERE overall_status = 'COMPLETED'
      AND primary_completion_date_type = 'ACTUAL'
      AND enrollment_duration_imputed = 0
      AND enrollment_duration_days IS NOT NULL
)
SELECT
    therapeutic_area,
    MAX(trial_count) AS trial_count,
    ROUND(AVG(days), 1) AS median_enrollment_days
FROM ranked
WHERE row_num IN ((trial_count + 1) / 2, (trial_count + 2) / 2)
GROUP BY therapeutic_area
ORDER BY median_enrollment_days DESC, therapeutic_area;
