# Answer table

All queries use these tables:

```sql
CREATE TABLE raw AS SELECT * FROM read_csv('orders.csv', all_varchar=true);
CREATE TABLE clean AS SELECT * FROM read_parquet('cleaned/orders_cleaned.parquet');
CREATE TABLE rider AS SELECT * FROM read_csv('cost_rider_by_hour.csv');
CREATE TABLE stores AS SELECT * FROM read_csv('stores.csv');
CREATE TABLE users AS SELECT * FROM read_csv('experiment_assignment.csv');
CREATE TABLE cust AS SELECT * FROM read_csv('customers.csv');

-- One row per delivered order, with its refund (order_id + '-R') attached
CREATE TABLE d AS
WITH ref AS (SELECT regexp_replace(order_id, '-R$', '') AS order_id, SUM(ABS(gmv)) AS refund
             FROM clean WHERE status='REFUNDED' GROUP BY 1)
SELECT o.*, COALESCE(ref.refund, 0) AS refund,
       created_at_ist >= TIMESTAMP '2026-09-28' AS live,
       CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       CASE WHEN hour(created_at_ist)<4 THEN '00-04' WHEN hour(created_at_ist)<12 THEN '04-12'
            WHEN hour(created_at_ist)<18 THEN '12-18' ELSE '18-24' END AS band,
       0.22*(gmv-discount) + delivery_fee - r.rider_cost_per_order - 7.0 AS order_margin
FROM clean o JOIN rider r ON r.hour = hour(o.created_at_ist)
LEFT JOIN ref USING (order_id)
WHERE status='DELIVERED';

-- Night store cost: every night-enabled store, every night since launch
CREATE TABLE store_cost AS
SELECT city, COUNT(*) * (SELECT date_diff('day', DATE '2026-09-28', MAX(created_at_ist)::DATE)+1 FROM d)
       * 2300.0 AS cost
FROM stores WHERE night_enabled GROUP BY city;

```

## q01_delivered

```
 delivered_orders
           316981
```

```sql
SELECT COUNT(*) AS delivered_orders FROM d
```

## q02_net_gmv_city

```
     city     net_gmv
Bengaluru 32123771.74
   Mumbai 29164027.49
 Gurugram 17017372.66
Hyderabad 16815852.52
```

```sql
SELECT city, ROUND(SUM(gmv-refund),2) AS net_gmv FROM d WHERE live GROUP BY 1 ORDER BY 2 DESC
```

## q03_night_share

```
 night_share_pct
           16.89
```

```sql
SELECT ROUND(100*AVG(is_night::INT),2) AS night_share_pct FROM d WHERE live
```

## q04_05_09

```
period  orders    aov  on_time_pct  refund_rate_pct
   Day  144383 575.30        66.58             1.81
 Night   29343 475.08        80.31             2.72
```

```sql
SELECT period, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov,
    ROUND(100*AVG((delivered_minutes<=promised_minutes)::INT),2) AS on_time_pct,
    ROUND(100*SUM(refund)/SUM(gmv),2) AS refund_rate_pct FROM d WHERE live GROUP BY 1 ORDER BY 1
```

## q06_margin

```
period  orders  margin_before_store  store_cost  margin_per_order  refunds_per_order
   Day  144383           14030314.0         0.0             97.17              10.42
 Night   29343            1429287.0   2060800.0            -21.52              12.92
```

```sql
SELECT period, COUNT(*) AS orders,
    ROUND(SUM(order_margin),0) AS margin_before_store,
    CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END AS store_cost,
    ROUND((SUM(order_margin)-CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END)/COUNT(*),2)
      AS margin_per_order,
    ROUND(SUM(refund)/COUNT(*),2) AS refunds_per_order FROM d WHERE live GROUP BY 1 ORDER BY 1
```

## q07_city_night_margin

```
     city  night_orders  margin_per_night_order
Hyderabad          5061                  -52.14
 Gurugram          5239                  -50.65
   Mumbai          8973                   -9.41
Bengaluru         10070                   -1.77
```

```sql
SELECT city, COUNT(*) AS night_orders,
    ROUND((SUM(order_margin)-ANY_VALUE(cost))/COUNT(*),2) AS margin_per_night_order
    FROM d JOIN store_cost USING (city) WHERE live AND is_night GROUP BY 1 ORDER BY 3
```

## margin_by_band_city

```
     city  band  orders  margin_per_order
Bengaluru 00-04   10070             -1.77
Bengaluru 04-12   10267             97.70
Bengaluru 12-18   16608             98.93
Bengaluru 18-24   21804             95.16
 Gurugram 00-04    5239            -50.65
 Gurugram 04-12    5413             98.12
 Gurugram 12-18    8958             98.86
 Gurugram 18-24   11399             96.42
Hyderabad 00-04    5061            -52.14
Hyderabad 04-12    5523             96.94
Hyderabad 12-18    8818             97.84
Hyderabad 18-24   11240             96.68
   Mumbai 00-04    8973             -9.41
   Mumbai 04-12    9342             97.62
   Mumbai 12-18   15250             97.93
   Mumbai 18-24   19761             96.31
```

```sql
SELECT city, band, COUNT(*) AS orders,
    ROUND((SUM(order_margin) - CASE WHEN band='00-04' THEN ANY_VALUE(cost) ELSE 0 END)/COUNT(*),2) AS margin_per_order
    FROM d JOIN store_cost USING (city) WHERE live GROUP BY city, band ORDER BY city, band
```

## q08_repeat

```
 night_customers  repeat_pct
            8968       85.72
```

```sql
SELECT COUNT(*) AS night_customers, ROUND(100*AVG((n>=2)::INT),2) AS repeat_pct
    FROM (SELECT customer_id, COUNT(*) AS n FROM d WHERE live AND is_night GROUP BY 1)
```

## q10_11_raw

```
 duplicate_rows  utc_rows
           3702    102224
```

```sql
SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows,
    COUNT(*) FILTER (WHERE TRIM(created_at) LIKE '%Z') AS utc_rows FROM raw
```

## q12_experiment

```
                              metric   free  control   diff  ci_low  ci_high  lift_pct      p_value
night orders per assigned user (Q12) 0.7467   0.6501 0.0966   0.067   0.1262     14.85 1.640000e-10
```

One row per assigned user, then averaged by group:

```sql
WITH o AS (SELECT customer_id,
   COUNT(*) FILTER (WHERE live AND is_night) AS night_orders,
   COUNT(*) FILTER (WHERE live AND NOT is_night) AS day_orders,
   COUNT(*) FILTER (WHERE NOT live) AS pre_orders,
   SUM(gmv) FILTER (WHERE live AND is_night) AS night_gmv,
   SUM(order_margin) FILTER (WHERE live AND is_night) AS night_margin,
   SUM(order_margin) FILTER (WHERE live) AS all_margin
 FROM d GROUP BY 1)
SELECT u.customer_id, experiment_group AS grp, city, signup_date,
   COALESCE(night_orders,0) AS night_orders, COALESCE(day_orders,0) AS day_orders,
   COALESCE(pre_orders,0) AS pre_orders, COALESCE(night_gmv,0) AS night_gmv,
   COALESCE(night_margin,0) AS night_margin, COALESCE(all_margin,0) AS all_margin
FROM users u LEFT JOIN o USING (customer_id) LEFT JOIN cust USING (customer_id)

```
