-- How long did terminated or suspended trials run, by phase and area?
WITH stopped AS (
    SELECT
        phase_std,
        therapeutic_area,
        julianday(completion_date) - julianday(start_date) AS days_to_stop
    FROM trials
    WHERE overall_status IN ('TERMINATED', 'SUSPENDED')
      AND completion_date_type = 'ACTUAL'
)
SELECT
    phase_std,
    therapeutic_area,
    COUNT(*) AS stopped_trials,
    ROUND(AVG(days_to_stop), 1) AS avg_days_to_stop
FROM stopped
WHERE days_to_stop > 0
GROUP BY phase_std, therapeutic_area
ORDER BY phase_std, avg_days_to_stop DESC, therapeutic_area;
