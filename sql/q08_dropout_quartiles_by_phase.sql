-- How do participant dropout rates vary within each trial phase?
WITH ranked AS (
    SELECT
        t.phase_std,
        p.dropout_rate,
        NTILE(4) OVER (
            PARTITION BY t.phase_std
            ORDER BY p.dropout_rate, p.nct_id
        ) AS dropout_quartile
    FROM participant_flow AS p
    JOIN trials AS t ON t.nct_id = p.nct_id
    WHERE p.dropout_rate BETWEEN 0 AND 1
)
SELECT
    phase_std,
    dropout_quartile,
    COUNT(*) AS trial_count,
    ROUND(100.0 * MIN(dropout_rate), 2) AS min_dropout_pct,
    ROUND(100.0 * AVG(dropout_rate), 2) AS avg_dropout_pct,
    ROUND(100.0 * MAX(dropout_rate), 2) AS max_dropout_pct
FROM ranked
GROUP BY phase_std, dropout_quartile
ORDER BY phase_std, dropout_quartile;
