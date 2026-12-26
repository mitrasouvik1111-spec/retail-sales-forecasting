-- name: seasonality_index
-- Seasonal index per sector and calendar month: each month's volume relative to its
-- centred 12-month average (classical decomposition), averaged over 2015-2019 and 2022-2025
-- to skip the pandemic years. 100 = an average month.
WITH centred AS (
    SELECT sector_id, month, volume_index,
           AVG(volume_index) OVER (PARTITION BY sector_id ORDER BY month
                                   ROWS BETWEEN 6 PRECEDING AND 5 FOLLOWING) AS ma12a,
           AVG(volume_index) OVER (PARTITION BY sector_id ORDER BY month
                                   ROWS BETWEEN 5 PRECEDING AND 6 FOLLOWING) AS ma12b
    FROM fact_retail_metrics
)
SELECT sector_id, MONTH(month) AS month_num, STRFTIME(MIN(month), '%b') AS month_name,
       ROUND(AVG(volume_index / ((ma12a + ma12b) / 2)) * 100, 1) AS seasonal_index
FROM centred
WHERE (YEAR(month) BETWEEN 2015 AND 2019 OR YEAR(month) BETWEEN 2022 AND 2025)
GROUP BY ALL
ORDER BY sector_id, month_num;

-- name: cost_of_living_gap
-- Value vs volume since January 2020: how much of sales growth was price, not quantity?
SELECT
    m.sector_id,
    s.sector_name,
    ROUND((AVG(m.value_index)  FILTER (WHERE YEAR(m.month) = 2025) /
           AVG(m.value_index)  FILTER (WHERE YEAR(m.month) = 2019) - 1) * 100, 1) AS value_growth_2019_2025_pct,
    ROUND((AVG(m.volume_index) FILTER (WHERE YEAR(m.month) = 2025) /
           AVG(m.volume_index) FILTER (WHERE YEAR(m.month) = 2019) - 1) * 100, 1) AS volume_growth_2019_2025_pct,
    ROUND((AVG(m.implied_price_index) FILTER (WHERE YEAR(m.month) = 2025) /
           AVG(m.implied_price_index) FILTER (WHERE YEAR(m.month) = 2019) - 1) * 100, 1) AS price_growth_2019_2025_pct
FROM fact_retail_metrics m
JOIN dim_sector s USING (sector_id)
GROUP BY ALL
ORDER BY ANY_VALUE(s.sort_order);

-- name: online_share_trend
-- Annual average online share by sector, with the change from the 2019 baseline.
WITH yearly AS (
    SELECT sector_id, YEAR(month) AS year, AVG(online_share_pct) AS online_share
    FROM fact_retail_metrics
    WHERE online_share_pct IS NOT NULL
    GROUP BY ALL
)
SELECT y.sector_id, y.year, ROUND(y.online_share, 1) AS online_share_pct,
       ROUND(y.online_share - b.online_share, 1)   AS pts_vs_2019
FROM yearly y
LEFT JOIN yearly b ON b.sector_id = y.sector_id AND b.year = 2019
ORDER BY y.sector_id, y.year;

-- name: peak_vs_trough
-- Every sector's all-time peak in annual volume and where 2025 stands against it.
WITH annual AS (
    SELECT sector_id, YEAR(month) AS year, AVG(volume_index) AS vol, COUNT(*) AS n
    FROM fact_retail_metrics
    WHERE volume_index IS NOT NULL
    GROUP BY ALL
    HAVING COUNT(*) = 12
),
ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY sector_id ORDER BY vol DESC) AS rk
    FROM annual
)
SELECT p.sector_id, p.year AS peak_year, ROUND(p.vol, 1) AS peak_volume,
       ROUND(c.vol, 1) AS volume_2025, ROUND((c.vol / p.vol - 1) * 100, 1) AS pct_below_peak
FROM ranked p
JOIN annual c ON c.sector_id = p.sector_id AND c.year = 2025
WHERE p.rk = 1
ORDER BY pct_below_peak;
