-- What reasons were reported for trials that stopped early?
WITH reason_counts AS (
    SELECT
        CASE
            WHEN NULLIF(TRIM(why_stopped_raw), '') IS NULL
                THEN 'No reason reported'
            ELSE reason_category
        END AS stop_reason,
        COUNT(*) AS stopped_trials
    FROM termination_reasons
    GROUP BY 1
)
SELECT
    stop_reason,
    stopped_trials,
    ROUND(100.0 * stopped_trials / SUM(stopped_trials) OVER (), 2)
        AS share_pct
FROM reason_counts
ORDER BY stopped_trials DESC, stop_reason;
