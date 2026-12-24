"""Step 1: Inspect the Zippto orders dataset. It only reads your data, never changes it.

Run:  python 01_inspect_data.py orders.csv
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

path = Path(sys.argv[1] if len(sys.argv) > 1 else "orders.csv")
if not path.exists():
    sys.exit(f"File not found: {path.resolve()}")

# 1. Load the file (CSV, Excel or Parquet)
ext = path.suffix.lower()
if ext == ".csv":
    df = pd.read_csv(path, low_memory=False)
elif ext in (".xlsx", ".xls"):
    df = pd.read_excel(path)  # only reads the first sheet
elif ext == ".parquet":
    df = pd.read_parquet(path)
else:
    sys.exit("Please use a .csv, .xlsx, .xls or .parquet file")

report = []


def show(title, content):
    block = f"\n=== {title} ===\n{content}"
    print(block)
    report.append(block)


# 2. Size
show("SIZE", f"Rows: {len(df):,}\nColumns: {df.shape[1]}\n"
             f"Memory: {df.memory_usage(deep=True).sum() / 1024**2:.1f} MB")

# 3. One line per column: type, missing values, unique values, examples
private_words = ("phone", "mobile", "email", "address", "customer_name")
private = [c for c in df.columns
           if any(w in str(c).lower().replace(" ", "_") for w in private_words)]
rows = []
for col in df.columns:
    is_private = col in private
    examples = "(hidden)" if is_private else " | ".join(
        df[col].dropna().astype(str).unique()[:3])
    rows.append({
        "column": col,
        "type": str(df[col].dtype),
        "missing": int(df[col].isna().sum()),
        "missing_%": round(df[col].isna().mean() * 100, 2),
        "unique": df[col].nunique(),
        "examples": examples[:80],
    })
show("COLUMNS", pd.DataFrame(rows).to_string(index=False))

# 4. Duplicates
show("DUPLICATES", f"Fully repeated rows: {df.duplicated().sum():,}")

# 5. Number columns: min, max, average (helps find strange values)
numbers = df.drop(columns=private).select_dtypes(include="number")
if not numbers.empty:
    show("NUMBER SUMMARY", numbers.describe().T.round(2).to_string())

# 6. Category columns (few different values), e.g. city or payment type
for col in df.drop(columns=private).select_dtypes(exclude="number").columns:
    if df[col].nunique() <= 30:
        show(f"VALUES IN '{col}'", df[col].value_counts(dropna=False).to_string())

# 7. Check the same data with DuckDB and SQL
con = duckdb.connect()
con.register("orders", df)
show("SQL ROW COUNT", con.sql("SELECT COUNT(*) AS total_rows FROM orders").df().to_string(index=False))
show("SQL TABLE STRUCTURE",
     con.sql("DESCRIBE orders").df()[["column_name", "column_type"]].to_string(index=False))

# 8. Save everything to a text file
Path("inspection_report.txt").write_text("\n".join(report), encoding="utf-8")
print("\nSaved: inspection_report.txt")
