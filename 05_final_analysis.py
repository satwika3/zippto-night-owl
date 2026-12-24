"""Questions, contribution margin and experiment.
Run from the project folder (needs cleaned/ plus the dataset files):  python 06_final_analysis.py"""
import json
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

cost = json.load(open("cost_sheet.json"))
GM, PACK, STORE = (cost["gross_margin_on_goods"], cost["packaging_cost_per_order"],
                   cost["night_store_cost_per_store_per_night_inr"])
Path("results").mkdir(exist_ok=True)
con = duckdb.connect()

def q(sql):
    return con.sql(sql).df()

def show(name, table):
    table.to_csv(f"results/{name}.csv", index=False)
    print(f"\n=== {name} ===\n{table.to_string(index=False)}")

con.execute(f"""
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
       {GM}*(gmv-discount) + delivery_fee - r.rider_cost_per_order - {PACK} AS order_margin
FROM clean o JOIN rider r ON r.hour = hour(o.created_at_ist)
LEFT JOIN ref USING (order_id)
WHERE status='DELIVERED';

-- Night store cost: every night-enabled store, every night since launch
CREATE TABLE store_cost AS
SELECT city, COUNT(*) * (SELECT date_diff('day', DATE '2026-09-28', MAX(created_at_ist)::DATE)+1 FROM d)
       * {STORE} AS cost
FROM stores WHERE night_enabled GROUP BY city;
""")

# Safety check: every refund must link to a delivered order
orphans = q("""SELECT COUNT(*) AS n FROM clean WHERE status='REFUNDED'
  AND regexp_replace(order_id,'-R$','') NOT IN (SELECT order_id FROM d)""").n[0]
print("Refunds without a delivered order:", orphans)

answers = {
 "q01_delivered": "SELECT COUNT(*) AS delivered_orders FROM d",
 "q02_net_gmv_city": "SELECT city, ROUND(SUM(gmv-refund),2) AS net_gmv FROM d WHERE live GROUP BY 1 ORDER BY 2 DESC",
 "q03_night_share": "SELECT ROUND(100*AVG(is_night::INT),2) AS night_share_pct FROM d WHERE live",
 "q04_05_09": """SELECT period, COUNT(*) AS orders, ROUND(AVG(gmv),2) AS aov,
    ROUND(100*AVG((delivered_minutes<=promised_minutes)::INT),2) AS on_time_pct,
    ROUND(100*SUM(refund)/SUM(gmv),2) AS refund_rate_pct FROM d WHERE live GROUP BY 1 ORDER BY 1""",
 "q06_margin": """SELECT period, COUNT(*) AS orders,
    ROUND(SUM(order_margin),0) AS margin_before_store,
    CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END AS store_cost,
    ROUND((SUM(order_margin)-CASE WHEN period='Night' THEN (SELECT SUM(cost) FROM store_cost) ELSE 0 END)/COUNT(*),2)
      AS margin_per_order,
    ROUND(SUM(refund)/COUNT(*),2) AS refunds_per_order FROM d WHERE live GROUP BY 1 ORDER BY 1""",
 "q07_city_night_margin": """SELECT city, COUNT(*) AS night_orders,
    ROUND((SUM(order_margin)-ANY_VALUE(cost))/COUNT(*),2) AS margin_per_night_order
    FROM d JOIN store_cost USING (city) WHERE live AND is_night GROUP BY 1 ORDER BY 3""",
 "margin_by_band_city": """SELECT city, band, COUNT(*) AS orders,
    ROUND((SUM(order_margin) - CASE WHEN band='00-04' THEN ANY_VALUE(cost) ELSE 0 END)/COUNT(*),2) AS margin_per_order
    FROM d JOIN store_cost USING (city) WHERE live GROUP BY city, band ORDER BY city, band""",
 "q08_repeat": """SELECT COUNT(*) AS night_customers, ROUND(100*AVG((n>=2)::INT),2) AS repeat_pct
    FROM (SELECT customer_id, COUNT(*) AS n FROM d WHERE live AND is_night GROUP BY 1)""",
 "q10_11_raw": """SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows,
    COUNT(*) FILTER (WHERE TRIM(created_at) LIKE '%Z') AS utc_rows FROM raw""",
}
for name, sql in answers.items():
    show(name, q(sql))
Path("results/queries.sql").write_text("".join(f"-- {n}\n{s};\n\n" for n, s in answers.items()))

# ---------- Experiment: one row per ASSIGNED user, zeros included ----------
u = q("""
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
""")
u["converted"] = (u.night_orders > 0).astype(float)
t, c = u[u.grp == "free_delivery"], u[u.grp == "control"]

def compare(label, a, b):
    """Difference in means (free - control), 95% CI and two-sided p-value (large samples)."""
    from math import erfc, sqrt
    diff = a.mean() - b.mean()
    se = sqrt(a.var()/len(a) + b.var()/len(b))
    return {"metric": label, "free": round(a.mean(), 4), "control": round(b.mean(), 4),
            "diff": round(diff, 4), "ci_low": round(diff-1.96*se, 4), "ci_high": round(diff+1.96*se, 4),
            "lift_pct": round(100*diff/b.mean(), 2), "p_value": float(f"{erfc(abs(diff/se)/sqrt(2)):.3g}")}

n = len(u)
z = (len(t) - n/2) / np.sqrt(n/4)
from math import erfc
print(f"\nAssigned: free {len(t):,}, control {len(c):,}, 50/50 split p-value {erfc(abs(z)/2**0.5):.3f}")
print("Duplicate assignments:", u.customer_id.duplicated().sum())
show("balance_city_pct", (pd.crosstab(u.city, u.grp, normalize="columns")*100).round(2).reset_index())
show("balance_before_launch", pd.DataFrame([
    compare("pre-launch orders", t.pre_orders, c.pre_orders),
    compare("days since signup", *[(pd.Timestamp("2026-09-28")-pd.to_datetime(g.signup_date)).dt.days for g in (t, c)])]))

rows = [compare("night orders per assigned user (Q12)", t.night_orders, c.night_orders),
        compare("conversion (share with a night order)", t.converted, c.converted),
        compare("night orders per converted user", t[t.converted == 1].night_orders, c[c.converted == 1].night_orders),
        compare("day orders per assigned user", t.day_orders, c.day_orders),
        compare("night margin per assigned user (before store cost)", t.night_margin, c.night_margin),
        compare("all-day margin per assigned user (before store cost)", t.all_margin, c.all_margin)]

# Ratio metrics (per order): bootstrap by user
rng = np.random.default_rng(42)
for label, col in [("night AOV", "night_gmv"), ("night margin per order (before store cost)", "night_margin")]:
    arr = [g[[col, "night_orders"]].to_numpy() for g in (t, c)]
    ratio = lambda x: x[:, 0].sum()/x[:, 1].sum()
    boot = [ratio(arr[0][rng.integers(0, len(t), len(t))]) - ratio(arr[1][rng.integers(0, len(c), len(c))])
            for _ in range(2000)]
    a, b = ratio(arr[0]), ratio(arr[1])
    lo, hi = np.percentile(boot, [2.5, 97.5])
    rows.append({"metric": label, "free": round(a, 2), "control": round(b, 2), "diff": round(a-b, 2),
                 "ci_low": round(lo, 2), "ci_high": round(hi, 2), "lift_pct": round(100*(a-b)/b, 2)})
show("experiment", pd.DataFrame(rows))

# Novelty: does the lift fade week by week?
w = q("""SELECT date_diff('day', DATE '2026-09-28', created_at_ist::DATE)//7 + 1 AS week,
    experiment_group AS grp, COUNT(*) AS orders
  FROM d JOIN users USING (customer_id) WHERE live AND is_night GROUP BY ALL""")
p = w.pivot(index="week", columns="grp", values="orders")
p["lift_pct"] = (100*((p.free_delivery/len(t))/(p.control/len(c))-1)).round(2)
show("experiment_weekly", p.reset_index())
show("delivery_fee_check", q("""SELECT experiment_group, period, ROUND(AVG(delivery_fee),2) AS avg_fee,
    ROUND(AVG((promo_code IS DISTINCT FROM 'NO_PROMO')::INT)*100,2) AS promo_pct
    FROM d JOIN users USING (customer_id) WHERE live GROUP BY 1,2 ORDER BY 1,2"""))
