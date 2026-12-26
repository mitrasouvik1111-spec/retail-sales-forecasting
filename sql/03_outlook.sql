-- 2027 outlook per sector and measure: forecast annual average vs 2026, where 2026 is
-- 11 months of actuals plus the December forecast. Uses the backtest-selected model.
WITH selected AS (
    SELECT sector_id, measure, month, forecast, lo80, hi80
    FROM fact_forecast
    WHERE is_selected
),
actual_long AS (
    SELECT sector_id, 'volume_index' AS measure, month, volume_index AS v FROM fact_retail_metrics
    UNION ALL
    SELECT sector_id, 'value_index', month, value_index FROM fact_retail_metrics
),
y2026 AS (
    SELECT sector_id, measure, AVG(v) AS avg_2026, COUNT(*) AS months
    FROM (
        SELECT sector_id, measure, month, v FROM actual_long
        WHERE YEAR(month) = 2026 AND v IS NOT NULL
        UNION ALL
        SELECT s.sector_id, s.measure, s.month, s.forecast
        FROM selected s
        WHERE YEAR(s.month) = 2026
          AND NOT EXISTS (SELECT 1 FROM actual_long a
                          WHERE a.sector_id = s.sector_id AND a.measure = s.measure
                            AND a.month = s.month AND a.v IS NOT NULL)
    )
    GROUP BY ALL
),
y2027 AS (
    SELECT sector_id, measure, AVG(forecast) AS avg_2027, AVG(lo80) AS lo80_2027, AVG(hi80) AS hi80_2027
    FROM selected
    WHERE YEAR(month) = 2027
    GROUP BY ALL
)
SELECT
    a.sector_id,
    d.sector_name,
    a.measure,
    ROUND(a.avg_2026, 2)                                  AS avg_index_2026,
    ROUND(b.avg_2027, 2)                                  AS avg_index_2027,
    ROUND((b.avg_2027 / a.avg_2026 - 1) * 100, 2)         AS growth_2027_pct,
    ROUND((b.lo80_2027 / a.avg_2026 - 1) * 100, 2)        AS growth_2027_lo80_pct,
    ROUND((b.hi80_2027 / a.avg_2026 - 1) * 100, 2)        AS growth_2027_hi80_pct
FROM y2026 a
JOIN y2027 b USING (sector_id, measure)
JOIN dim_sector d USING (sector_id)
ORDER BY d.sort_order, a.measure;
