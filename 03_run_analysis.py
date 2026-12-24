"""Run from your project folder:  python 03_run_analysis.py"""
from pathlib import Path
import duckdb

parts = Path("03_analysis.sql").read_text().split("-- name: ")
con = duckdb.connect()
con.execute(parts[0])          # creates the filtered view and shared measures
Path("results").mkdir(exist_ok=True)
for part in parts[1:]:
    name, query = part.split("\n", 1)
    result = con.sql(query).df()
    result.to_csv(f"results/{name}.csv", index=False)
    print(f"\n=== {name} ===\n{result.to_string(index=False)}")
