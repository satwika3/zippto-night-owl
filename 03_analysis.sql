-- Launch filter: 28 Sep 2026 00:00 IST onwards. Night: 00:00 to 03:59:59 IST.
CREATE OR REPLACE VIEW base AS
SELECT *, CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       hour(created_at_ist) AS order_hour
FROM read_parquet('cleaned/orders_cleaned.parquet')
WHERE created_at_ist >= TIMESTAMP '2026-09-28 00:00:00';

-- One reusable set of measures, so every query uses the same definitions
CREATE OR REPLACE MACRO metrics() AS TABLE
SELECT period, city, store_id, order_hour,
       1 AS orders,
       (status = 'DELIVERED')::INT AS delivered,
       (status = 'CANCELLED')::INT AS cancelled,
       (status = 'REFUNDED')::INT  AS refunded,
       CASE WHEN status = 'DELIVERED' THEN gmv ELSE 0 END AS gmv,
       CASE WHEN status = 'REFUNDED' THEN abs(gmv) ELSE 0 END AS refunds,
       CASE WHEN status = 'DELIVERED' THEN delivered_minutes END AS minutes,
       CASE WHEN status = 'DELIVERED'
            THEN (delivered_minutes <= promised_minutes)::INT END AS on_time
FROM base;

-- name: period_summary
SELECT period, COUNT(*) AS orders, SUM(delivered) AS delivered_orders,
       ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refunds), 2) AS refunds,
       ROUND(SUM(gmv) - SUM(refunds), 2) AS net_gmv,
       ROUND(SUM(gmv) / NULLIF(SUM(delivered), 0), 2) AS aov,
       ROUND(100 * AVG(refunded), 2) AS refund_rate_pct,
       ROUND(100 * AVG(cancelled), 2) AS cancel_rate_pct,
       ROUND(AVG(minutes), 2) AS avg_delivery_min,
       ROUND(100 * AVG(on_time), 2) AS on_time_pct
FROM metrics() GROUP BY period ORDER BY period;

-- name: city_performance
SELECT city, period, COUNT(*) AS orders, SUM(delivered) AS delivered_orders,
       ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refunds), 2) AS refunds,
       ROUND(SUM(gmv) - SUM(refunds), 2) AS net_gmv,
       ROUND(SUM(gmv) / NULLIF(SUM(delivered), 0), 2) AS aov,
       ROUND(100 * AVG(refunded), 2) AS refund_rate_pct,
       ROUND(100 * AVG(cancelled), 2) AS cancel_rate_pct,
       ROUND(AVG(minutes), 2) AS avg_delivery_min,
       ROUND(100 * AVG(on_time), 2) AS on_time_pct
FROM metrics() GROUP BY city, period ORDER BY city, period;

-- name: store_performance
SELECT city, store_id, period, COUNT(*) AS orders, SUM(delivered) AS delivered_orders,
       ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refunds), 2) AS refunds,
       ROUND(SUM(gmv) - SUM(refunds), 2) AS net_gmv,
       ROUND(SUM(gmv) / NULLIF(SUM(delivered), 0), 2) AS aov,
       ROUND(100 * AVG(refunded), 2) AS refund_rate_pct,
       ROUND(100 * AVG(cancelled), 2) AS cancel_rate_pct,
       ROUND(AVG(minutes), 2) AS avg_delivery_min,
       ROUND(100 * AVG(on_time), 2) AS on_time_pct
FROM metrics() GROUP BY city, store_id, period ORDER BY city, store_id, period;

-- name: hourly_performance
SELECT order_hour, period, COUNT(*) AS orders, SUM(delivered) AS delivered_orders,
       ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refunds), 2) AS refunds,
       ROUND(SUM(gmv) - SUM(refunds), 2) AS net_gmv,
       ROUND(SUM(gmv) / NULLIF(SUM(delivered), 0), 2) AS aov,
       ROUND(100 * AVG(refunded), 2) AS refund_rate_pct,
       ROUND(100 * AVG(cancelled), 2) AS cancel_rate_pct,
       ROUND(AVG(minutes), 2) AS avg_delivery_min,
       ROUND(100 * AVG(on_time), 2) AS on_time_pct
FROM metrics() GROUP BY order_hour, period ORDER BY order_hour;

-- name: night_stores_only
-- Same measures, only for stores that have delivered at least one night order
SELECT period, COUNT(*) AS orders, SUM(delivered) AS delivered_orders,
       ROUND(SUM(gmv), 2) AS gmv, ROUND(SUM(refunds), 2) AS refunds,
       ROUND(SUM(gmv) - SUM(refunds), 2) AS net_gmv,
       ROUND(SUM(gmv) / NULLIF(SUM(delivered), 0), 2) AS aov,
       ROUND(100 * AVG(refunded), 2) AS refund_rate_pct,
       ROUND(100 * AVG(cancelled), 2) AS cancel_rate_pct,
       ROUND(AVG(minutes), 2) AS avg_delivery_min,
       ROUND(100 * AVG(on_time), 2) AS on_time_pct
FROM metrics()
WHERE store_id IN (SELECT DISTINCT store_id FROM base WHERE is_night AND status = 'DELIVERED')
GROUP BY period ORDER BY period;
