"""Creates the Power BI tables. Run after 02_clean_data.py:  python 07_export_powerbi.py"""
import json
from pathlib import Path
import duckdb

cost = json.load(open("cost_sheet.json"))
GM, PACK = cost["gross_margin_on_goods"], cost["packaging_cost_per_order"]
STORE = cost["night_store_cost_per_store_per_night_inr"]
out = Path("powerbi")
out.mkdir(exist_ok=True)
con = duckdb.connect()
con.execute("""
CREATE TABLE clean AS SELECT * FROM read_parquet('cleaned/orders_cleaned.parquet');
CREATE TABLE rider AS SELECT * FROM read_csv('cost_rider_by_hour.csv');
CREATE TABLE dim_store AS SELECT * FROM read_csv('stores.csv');
CREATE TABLE dim_customer AS SELECT * FROM read_csv('experiment_assignment.csv');
CREATE TABLE dim_band AS SELECT * FROM (VALUES ('00-04'),('04-12'),('12-18'),('18-24')) t(band);
""")
con.execute(f"""
CREATE TABLE fact_orders AS
WITH ref AS (SELECT regexp_replace(order_id,'-R$','') AS order_id, SUM(ABS(gmv)) AS refund
             FROM clean WHERE status='REFUNDED' GROUP BY 1)
SELECT order_id, customer_id, store_id, created_at_ist::DATE AS order_date,
  hour(created_at_ist) AS order_hour,
  CASE WHEN hour(created_at_ist)<4 THEN '00-04' WHEN hour(created_at_ist)<12 THEN '04-12'
       WHEN hour(created_at_ist)<18 THEN '12-18' ELSE '18-24' END AS band,
  gmv, COALESCE(refund,0) AS refund,
  (delivered_minutes<=promised_minutes)::INT AS on_time,
  {GM}*(gmv-discount) + delivery_fee - rider_cost_per_order - {PACK} AS order_margin
FROM clean JOIN rider ON rider.hour = hour(created_at_ist)
LEFT JOIN ref USING (order_id) WHERE status='DELIVERED';

CREATE TABLE dim_date AS
SELECT d::DATE AS date, date_diff('day', DATE '2026-08-03', d::DATE)//7 + 1 AS week_no,
  CASE WHEN d >= DATE '2026-09-28' THEN 'Since launch' ELSE 'Before launch' END AS phase
FROM generate_series(DATE '2026-08-03', (SELECT MAX(order_date) FROM fact_orders), INTERVAL 1 DAY) t(d);

CREATE TABLE fact_store_nights AS
SELECT date, store_id, '00-04' AS band, {STORE} AS store_cost
FROM dim_date CROSS JOIN dim_store WHERE night_enabled AND phase='Since launch';
""")
for t in ["fact_orders", "fact_store_nights", "dim_date", "dim_store", "dim_customer", "dim_band"]:
    con.execute(f"COPY {t} TO 'powerbi/{t}.csv' (HEADER)")
    print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])

print(con.execute("""
SELECT ROUND((SUM(order_margin) - (SELECT SUM(store_cost) FROM fact_store_nights)) / COUNT(*), 2)
FROM fact_orders WHERE band='00-04' AND order_date >= DATE '2026-09-28'
""").fetchone(), "<- night margin per order")
