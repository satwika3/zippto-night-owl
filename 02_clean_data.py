"""Step 2: Check and clean the Zippto orders data. The original file is never changed.

Run:  python 02_clean_data.py orders.csv
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

# Time zone of timestamps that have no "Z". Check the TIME ZONE EVIDENCE output.
NAIVE_TZ = "Asia/Kolkata"   # change to "UTC" if the evidence says so

source = Path(sys.argv[1] if len(sys.argv) > 1 else "orders.csv")
out = Path("cleaned")
out.mkdir(exist_ok=True)

readers = {".csv": pd.read_csv, ".xlsx": pd.read_excel, ".parquet": pd.read_parquet}
if source.suffix.lower() not in readers:
    sys.exit("Please use a .csv, .xlsx or .parquet file")
df = readers[source.suffix.lower()](source)

log = []


def record(step, affected, note):
    log.append({"step": step, "rows_affected": int(affected),
                "rows_after": len(df), "note": note})
    print(f"{step}: {int(affected):,} rows affected, {len(df):,} rows now")


record("0 Load", 0, "Original data")

# 1. Exact copies add nothing, so remove them
copies = df.duplicated()
df = df[~copies].copy()
record("1 Remove exact copies", copies.sum(), "All columns identical")

# 2. One spelling per city
city_map = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
            "mumbai": "Mumbai", "bombay": "Mumbai",
            "gurugram": "Gurugram", "gurgaon": "Gurugram",
            "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
new_city = df["city"].str.strip().str.lower().map(city_map)
if new_city.isna().any():
    sys.exit(f"Unknown city names: {df.loc[new_city.isna(), 'city'].unique()}")
changed = (new_city != df["city"]).sum()
df["city"] = new_city
record("2 Standardise city", changed, "Spelling or capital letters fixed")

# 3. Convert all timestamps to India time (IST)
raw = df["created_at"].astype(str).str.strip()
has_zone = raw.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True)

print("\nTIMESTAMP PATTERNS (9 = any digit)")
print(raw.str.replace(r"\d", "9", regex=True).value_counts().to_string())

with_zone = pd.to_datetime(raw[has_zone], format="ISO8601", utc=True, errors="coerce")
written = pd.to_datetime(raw[~has_zone], format="ISO8601", errors="coerce")
naive_utc = written.dt.tz_localize(NAIVE_TZ).dt.tz_convert("UTC")
utc = pd.concat([with_zone, naive_utc]).reindex(df.index)

# Evidence: the same order_id recorded both with and without a zone
a = pd.DataFrame({"order_id": df.loc[with_zone.index, "order_id"], "utc": with_zone.dt.tz_localize(None)})
b = pd.DataFrame({"order_id": df.loc[written.index, "order_id"], "written": written})
pairs = a.merge(b, on="order_id").dropna()
print("\nTIME ZONE EVIDENCE: hours between the two versions of the same order")
if pairs.empty:
    print("No matching pairs. Please confirm the time zone with your data owner.")
else:
    gap = (pairs["written"] - pairs["utc"]).dt.total_seconds() / 3600
    print(gap.round(1).value_counts().head(5).to_string())
    print("Mostly 5.5 means no-zone times are IST. Mostly 0.0 means they are UTC.")

df["created_at_ist"] = utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
record("3a Convert zoned times to IST", has_zone.sum(), "Had Z or an offset")
record("3b Read times without a zone", (~has_zone).sum(), f"Assumed {NAIVE_TZ}")
record("3c Unreadable timestamps", df["created_at_ist"].isna().sum(), "Kept, left blank")

# 4. Remove test orders (an ID marked as test on any row is treated as a test)
test = df["order_id"].isin(df.loc[df["is_test"], "order_id"])
df = df[~test].copy()
record("4 Remove test orders", test.sum(), "Not real business")

# 5. Repeated order_id: keep one row per order
compare = [c for c in df.columns if c != "created_at"]  # compare the converted time
same = df.duplicated(subset=compare)
df = df[~same].copy()
record("5a Remove copies found after cleaning", same.sum(), "Differed only in formatting")

conflict = df["order_id"].duplicated(keep=False)
df[conflict].sort_values("order_id").to_csv(out / "conflicting_orders.csv", index=False)
if conflict.any():
    differs = df[conflict].groupby("order_id")[compare].nunique(dropna=False).gt(1).sum()
    print("\nColumns that disagree (number of orders):")
    print(differs[differs > 0].to_string())

# Provisional rule: keep the app row first, otherwise the first row in the file
df["had_conflict"] = conflict
order = df["source_system"].ne("app").sort_values(kind="stable").index
extra = df.loc[order, "order_id"].duplicated()
df = df.drop(extra[extra].index)
record("5b Resolve conflicting repeats", extra.sum(), "Kept app row first")

# 6. Add helpful columns (nothing is deleted)
df["promo_code"] = df["promo_code"].fillna("NO_PROMO")
record("6a Label blank promo codes", df["promo_code"].eq("NO_PROMO").sum(), "Blank = no promo")

df["gmv_is_negative"] = df["gmv"] < 0
record("6b Flag negative GMV", df["gmv_is_negative"].sum(), "Kept for review")

# Official night hours: 12:00 AM up to, but not including, 4:00 AM IST
df["is_night"] = df["created_at_ist"].dt.hour.lt(4).astype("boolean")
df.loc[df["created_at_ist"].isna(), "is_night"] = pd.NA
record("6c Flag night orders", df["is_night"].sum(), "00:00:00 to 03:59:59 IST")

odd = df["delivered_minutes"].isna() != df["status"].ne("DELIVERED")
record("6d Check delivery time gaps", odd.sum(), "Rows where blanks do not match status")

# 7. Save new files and check them with SQL
df.to_csv(out / "orders_cleaned.csv", index=False)
duckdb.sql(f"COPY (SELECT * FROM df) TO '{(out / 'orders_cleaned.parquet').as_posix()}' (FORMAT PARQUET)")
pd.DataFrame(log).to_csv(out / "cleaning_log.csv", index=False)

print("\nFINAL CHECK")
print(duckdb.sql("""
    SELECT COUNT(*) AS total_rows,
           COUNT(DISTINCT order_id) AS unique_orders,
           COUNT(DISTINCT city) AS cities,
           COUNT(*) FILTER (WHERE is_night) AS night_orders,
           MIN(created_at_ist) AS first_order,
           MAX(created_at_ist) AS last_order
    FROM df
""").df().T.to_string(header=False))
print(f"\nSaved in folder: {out.resolve()}")
