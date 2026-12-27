-- Which therapeutic areas have the highest average trial dropout rate?
WITH trial_areas AS (
    SELECT DISTINCT nct_id, therapeutic_area
    FROM trial_conditions
    WHERE therapeutic_area IS NOT NULL
),
area_dropout AS (
    SELECT
        a.therapeutic_area,
        COUNT(*) AS trials_with_flow,
        AVG(p.dropout_rate) AS avg_dropout_rate
    FROM participant_flow AS p
    JOIN trial_areas AS a ON a.nct_id = p.nct_id
    GROUP BY a.therapeutic_area
    HAVING COUNT(*) >= 20
),
ranked AS (
    SELECT *,
           RANK() OVER (ORDER BY avg_dropout_rate DESC) AS dropout_rank
    FROM area_dropout
)
SELECT
    dropout_rank,
    therapeutic_area,
    trials_with_flow,
    ROUND(100.0 * avg_dropout_rate, 2) AS avg_dropout_pct
FROM ranked
WHERE dropout_rank <= 10
ORDER BY dropout_rank, therapeutic_area;
