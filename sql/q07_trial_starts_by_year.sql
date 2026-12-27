-- How many trials started each year, and what is the running total?
WITH annual_starts AS (
    SELECT
        CAST(strftime('%Y', start_date) AS INTEGER) AS start_year,
        COUNT(*) AS trials_started
    FROM trials
    WHERE start_date_type = 'ACTUAL'
    AND date(start_date) <= '2026-12-17'
    GROUP BY 1
)
SELECT
    start_year,
    trials_started,
    SUM(trials_started) OVER (
        ORDER BY start_year ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_trials
FROM annual_starts
ORDER BY start_year;
