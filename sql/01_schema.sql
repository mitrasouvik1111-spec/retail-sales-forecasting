-- Star schema for the Power BI model. stg_series and stg_sector are loaded by Python
-- from the ONS file; everything below is plain SQL.

-- Sector dimension
CREATE OR REPLACE TABLE dim_sector AS
SELECT
    sector_id,
    sector_name,
    value_cdid,
    volume_cdid,
    online_cdid,
    CASE sector_id
        WHEN 'ALL'       THEN 0 WHEN 'FOOD'     THEN 1 WHEN 'NONFOOD' THEN 2
        WHEN 'CLOTHING'  THEN 3 WHEN 'HOUSEHOLD' THEN 4 WHEN 'OTHER'  THEN 5
        WHEN 'NONSTORE'  THEN 6 WHEN 'FUEL'     THEN 7
    END AS sort_order,
    sector_id IN ('CLOTHING', 'HOUSEHOLD', 'OTHER') AS is_nonfood_subsector
FROM stg_sector;

-- Date dimension: one row per month, from the first observation to the end of the forecast horizon
CREATE OR REPLACE TABLE dim_date AS
SELECT
    d::DATE                                   AS month,
    YEAR(d)                                   AS year,
    MONTH(d)                                  AS month_num,
    STRFTIME(d, '%b')                         AS month_name,
    'Q' || QUARTER(d)                         AS quarter,
    STRFTIME(d, '%Y-%m')                      AS year_month,
    MONTH(d) IN (11, 12)                      AS is_golden_quarter_peak,
    d BETWEEN DATE '2020-03-01' AND DATE '2021-06-01' AS is_covid_disruption
FROM GENERATE_SERIES(DATE '1988-01-01', DATE '2027-12-01', INTERVAL 1 MONTH) AS t(d);

-- Monthly fact table, wide by measure
CREATE OR REPLACE TABLE fact_retail_monthly AS
SELECT
    sector_id,
    month::DATE                                                   AS month,
    MAX(value) FILTER (WHERE measure = 'value_index')             AS value_index,
    MAX(value) FILTER (WHERE measure = 'volume_index')            AS volume_index,
    MAX(value) FILTER (WHERE measure = 'online_share_pct')        AS online_share_pct,
    MAX(value) FILTER (WHERE measure = 'avg_weekly_sales_gbp_m')  AS avg_weekly_sales_gbp_m
FROM stg_series
GROUP BY ALL;

-- Derived metrics: implied price (value / volume), YoY growth, 12-month rolling growth
CREATE OR REPLACE TABLE fact_retail_metrics AS
WITH base AS (
    SELECT *,
           value_index / NULLIF(volume_index, 0) * 100 AS implied_price_index
    FROM fact_retail_monthly
),
lagged AS (
    SELECT *,
           LAG(value_index, 12)         OVER w AS value_index_ly,
           LAG(volume_index, 12)        OVER w AS volume_index_ly,
           LAG(implied_price_index, 12) OVER w AS price_index_ly,
           SUM(volume_index) OVER (w ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)  AS volume_12m,
           SUM(volume_index) OVER (w ROWS BETWEEN 23 PRECEDING AND 12 PRECEDING) AS volume_12m_ly,
           COUNT(volume_index) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS n_24m
    FROM base
    WINDOW w AS (PARTITION BY sector_id ORDER BY month)
)
SELECT
    sector_id, month, value_index, volume_index, online_share_pct, avg_weekly_sales_gbp_m,
    ROUND(implied_price_index, 2)                                              AS implied_price_index,
    ROUND((value_index  / value_index_ly  - 1) * 100, 2)                       AS value_yoy_pct,
    ROUND((volume_index / volume_index_ly - 1) * 100, 2)                       AS volume_yoy_pct,
    ROUND((implied_price_index / price_index_ly - 1) * 100, 2)                 AS price_yoy_pct,
    CASE WHEN n_24m = 24 THEN ROUND((volume_12m / volume_12m_ly - 1) * 100, 2) END AS volume_12m_growth_pct
FROM lagged;
