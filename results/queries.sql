-- q01_delivered
SELECT COUNT(*) AS delivered_orders FROM d;

-- q02_net_gmv_city
SELECT city, ROUND(SUM(gmv-refund),2) AS net_gmv FROM d WHERE live GROUP BY 1 ORDER BY 2 DESC;

-- q03_night_share
SELECT ROUND(100*AVG(is_night::INT),2) AS night_share_pct FROM d WHERE live;

-- q04_05_09
SELECT period, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov,
    ROUND(100*AVG((delivered_minutes<=promised_minutes)::INT),2) AS on_time_pct,
    ROUND(100*SUM(refund)/SUM(gmv),2) AS refund_rate_pct FROM d WHERE live GROUP BY 1 ORDER BY 1;

-- q06_margin
SELECT period, COUNT(*) AS orders,
    ROUND(SUM(order_margin),0) AS margin_before_store,
    CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END AS store_cost,
    ROUND((SUM(order_margin)-CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END)/COUNT(*),2)
      AS margin_per_order,
    ROUND(SUM(refund)/COUNT(*),2) AS refunds_per_order FROM d WHERE live GROUP BY 1 ORDER BY 1;

-- q07_city_night_margin
SELECT city, COUNT(*) AS night_orders,
    ROUND((SUM(order_margin)-ANY_VALUE(cost))/COUNT(*),2) AS margin_per_night_order
    FROM d JOIN store_cost USING (city) WHERE live AND is_night GROUP BY 1 ORDER BY 3;

-- margin_by_band_city
SELECT city, band, COUNT(*) AS orders,
    ROUND((SUM(order_margin) - CASE WHEN band='00-04' THEN ANY_VALUE(cost) ELSE 0 END)/COUNT(*),2) AS margin_per_order
    FROM d JOIN store_cost USING (city) WHERE live GROUP BY city, band ORDER BY city, band;

-- q08_repeat
SELECT COUNT(*) AS night_customers, ROUND(100*AVG((n>=2)::INT),2) AS repeat_pct
    FROM (SELECT customer_id, COUNT(*) AS n FROM d WHERE live AND is_night GROUP BY 1);

-- q10_11_raw
SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows,
    COUNT(*) FILTER (WHERE TRIM(created_at) LIKE '%Z') AS utc_rows FROM raw;

