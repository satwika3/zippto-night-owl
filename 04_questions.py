"""Answers the business questions.  Run from your project folder:  python 04_questions.py"""
import duckdb

con = duckdb.connect()
con.execute("""
CREATE VIEW orders AS SELECT * FROM read_parquet('cleaned/orders_cleaned.parquet');
CREATE VIEW live AS SELECT * FROM orders WHERE created_at_ist >= TIMESTAMP '2026-09-28';
CREATE VIEW delivered AS SELECT * FROM live WHERE status = 'DELIVERED';
""")

period = "CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period"
questions = [
 ("Q1 Delivered orders, all 16 weeks",
  "SELECT COUNT(*) AS delivered_orders FROM orders WHERE status = 'DELIVERED'"),
 ("Q2 Net GMV by city since launch",
  """SELECT city, ROUND(SUM(CASE WHEN status='DELIVERED' THEN gmv ELSE 0 END)
       - SUM(CASE WHEN status='REFUNDED' THEN ABS(gmv) ELSE 0 END), 2) AS net_gmv
     FROM live GROUP BY city ORDER BY net_gmv DESC"""),
 ("Q3 Night share of delivered orders (%)",
  "SELECT ROUND(100 * AVG(is_night::INT), 2) AS night_share_pct FROM delivered"),
 ("Q4 AOV, night and day",
  f"SELECT {period}, ROUND(AVG(gmv), 2) AS aov FROM delivered GROUP BY 1 ORDER BY 1"),
 ("Q5 On-time %, night and day",
  f"""SELECT {period}, ROUND(100 * AVG((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
      FROM delivered GROUP BY 1 ORDER BY 1"""),
 ("Q8 Night repeat rate (%)",
  """SELECT COUNT(*) AS night_customers, COUNT(*) FILTER (WHERE n >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE n >= 2) / COUNT(*), 2) AS repeat_rate_pct
     FROM (SELECT customer_id, COUNT(*) AS n FROM delivered WHERE is_night GROUP BY 1)"""),
 ("Q9 Refunded GMV as % of delivered GMV",
  f"""SELECT {period}, ROUND(100 * SUM(CASE WHEN status='REFUNDED' THEN ABS(gmv) ELSE 0 END)
       / SUM(CASE WHEN status='DELIVERED' THEN gmv ELSE 0 END), 2) AS refund_rate_pct
      FROM live GROUP BY 1 ORDER BY 1"""),
]

# Q10 and Q11 need the original raw file in the project folder
from pathlib import Path
if Path("orders.csv").exists():
    con.execute("CREATE VIEW raw AS SELECT * FROM read_csv('orders.csv', all_varchar=true)")
    questions += [
     ("Q10 Duplicate order rows",
      "SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows FROM raw"),
     ("Q11 Raw rows with UTC timestamps",
      "SELECT COUNT(*) AS utc_rows FROM raw WHERE TRIM(created_at) LIKE '%Z'"),
    ]
else:
    print("orders.csv not found, so Q10 and Q11 were skipped")

lines = ["# Answer table"]
for title, sql in questions:
    result = con.sql(sql).df().to_string(index=False)
    print(f"\n{title}\n{result}")
    lines.append(f"\n## {title}\n\n```\n{result}\n```\n\n```sql\n{sql}\n```")
open("answer_table.md", "w").write("\n".join(lines) + "\n")
