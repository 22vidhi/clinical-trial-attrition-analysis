-- What percentage of closed trials stopped early?
WITH trial_counts AS (
    SELECT
        COUNT(*) AS closed_trials,
        COUNT(CASE
            WHEN overall_status IN ('TERMINATED', 'SUSPENDED', 'WITHDRAWN')
            THEN 1
        END) AS stopped_early
    FROM trials
    WHERE overall_status IN (
        'COMPLETED', 'TERMINATED', 'SUSPENDED', 'WITHDRAWN'
    )
)
SELECT
    closed_trials,
    stopped_early,
    ROUND(100.0 * stopped_early / NULLIF(closed_trials, 0), 2)
        AS termination_rate_pct
FROM trial_counts;
