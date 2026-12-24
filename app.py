"""Zippto Night Owl Analytics dashboard.
Report pages read results/*.json (the values in your reports). Live pages read data/*.parquet. Nothing is written."""
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import dashboard.ui as ui
import dashboard.why as why

st.set_page_config(page_title="Zippto Night Owl Analytics", page_icon="🦉", layout="wide")
HERE = Path(__file__).parent
NIGHT = "00-04"


@st.cache_data
def load_results():
    r = HERE / "results"
    return (json.loads((r / "content.json").read_text(encoding="utf-8"))["docs"],
            json.loads((r / "metrics.json").read_text(encoding="utf-8")))


@st.cache_data
def load_data():
    t = {n: pd.read_parquet(HERE / "data" / f"{n}.parquet") for n in
         ["fact_orders", "fact_store_nights", "dim_date", "dim_store", "dim_customer"]}
    o, n, d, s, u = t.values()
    o["order_date"] = pd.to_datetime(o["order_date"])
    d["date"], n["date"] = pd.to_datetime(d["date"]), pd.to_datetime(n["date"])
    o = (o.merge(d, left_on="order_date", right_on="date").merge(s[["store_id", "city"]], on="store_id")
          .merge(u[["customer_id", "experiment_group"]], on="customer_id", how="left"))
    n = n.merge(d, on="date").merge(s[["store_id", "city"]], on="store_id")
    return o, n, u


try:
    DOCS, M = load_results()
    orders, nights, users = load_data()
except FileNotFoundError as error:
    st.error(f"Missing file: {error.filename}. Keep the data and results folders inside dashboard.")
    st.stop()

live = orders[orders.phase == "Since launch"]
night, day = live[live.band == NIGHT], live[live.band != NIGHT]
ln = nights[nights.phase == "Since launch"]


def kpis(x, cost):
    count = x.customer_id.value_counts()
    return {"Orders": len(x), "GMV": x.gmv.sum(), "Net GMV": x.gmv.sum() - x.refund.sum(), "AOV": x.gmv.mean(),
            "Margin per order": (x.order_margin.sum() - cost) / len(x),
            "Repeat rate %": 100 * (count >= 2).mean(), "On-time %": 100 * x.on_time.mean()}


def money(v):
    sign, v = "-" if v < 0 else "", abs(v)
    if v >= 1e7:
        return f"{sign}₹{v / 1e7:,.2f} Cr"
    return f"{sign}₹{v / 1e5:,.2f} L" if v >= 1e5 else f"{sign}₹{v:,.2f}"


def section(doc, start):
    """Report blocks under one heading, up to the next heading of the same level."""
    blocks = DOCS[doc]
    i = next((i for i, b in enumerate(blocks) if b[0] in ("h1", "h2") and b[1].startswith(start)), None)
    if i is None:
        return []
    out = []
    for b in blocks[i + 1:]:
        if b[0] == blocks[i][0] or b[0] == "h1":
            break
        out.append(b)
    return out


def render(blocks):
    """Show report content on screen, word for word."""
    for b in blocks:
        kind = b[0]
        if kind in ("h1", "h2", "title"):
            st.subheader(b[1])
        elif kind == "p":
            st.write(b[1])
        elif kind == "note":
            st.error(b[1])
        elif kind == "bullets":
            st.markdown("\n".join(f"- {x}" for x in b[1]))
        elif kind == "table":
            ui.table(b[1], b[2])
        elif kind == "code":
            st.code(b[1], language="sql")
        elif kind == "kpi":
            ui.cards([tuple(x) for x in b[1]])


def answers():
    return list(M["answers"].items())


# ---------- sidebar ----------
WHY = "💡 Why Loss & Way Out"
PAGES = ["🏠 Overview", "❓ 12 Questions", "✅ Core Requirements", "📊 Click & Explore", "📐 Deep Statistics",
         "🧭 Walkthrough", "📝 Summary Report", "📁 Report Files", "🎁 Bonus"]
with st.sidebar:
    st.header("🦉 ZIPPTO")
    st.toggle("🌙 Dark mode", key="dark")
    page = st.radio("Pages", PAGES[:1] + [WHY] + PAGES[1:])
ui.css()
ui.hero("ZIPPTO – NIGHT OWL ANALYTICS",
        "Data-driven analysis of midnight grocery delivery profitability · Night = 12 AM to 4 AM IST")

# ---------- live filters and click selections ----------
st.session_state.setdefault("pick", {})
pick = st.session_state.pick
LIVE_PAGES = PAGES[3:5]
chosen = {}
if page in LIVE_PAGES:
    with st.sidebar:
        st.header("Filters")
        phase = st.radio("Period", ["Since launch", "Before launch", "All 16 weeks"])
        for col, label in [("city", "City"), ("store_id", "Store"), ("band", "Hour band"),
                           ("week_no", "Week"), ("experiment_group", "Experiment group")]:
            chosen[col] = st.multiselect(label, sorted(orders[col].dropna().unique()), placeholder="All", key=f"f_{col}")

        def reset():
            for key in list(st.session_state):
                if key.startswith("f_"):
                    del st.session_state[key]
            st.session_state.pick = {}
        st.button("Reset filters and clicks", on_click=reset)
else:
    phase = "Since launch"


def filtered(skip=None):
    """Orders and store-nights after sidebar filters and chart clicks (a chart ignores its own click)."""
    x, n = orders, nights
    if phase != "All 16 weeks":
        x, n = x[x.phase == phase], n[n.phase == phase]
    for col, values in chosen.items():
        if values:
            x = x[x[col].isin(values)]
            n = n[n[col].isin(values)] if col in n else n
    for col, value in pick.items():
        if col != skip:
            x = x[x[col] == value]
            n = n[n[col] == value] if col in n else n
    return x, n


def cost_split():
    return bool(chosen.get("experiment_group")) or "order_hour" in pick


def clicked(key, dim):
    points = st.session_state[key]["selection"]["points"]
    if points:
        value = points[0]["x"]
        st.session_state.pick[dim] = value if isinstance(value, str) else int(value)


def detail_chart(x, y, title, key, kind="bar", fmt=",.0f"):
    """A chart with a click read-out under it."""
    def keep(k):
        points = st.session_state[k]["selection"]["points"]
        if points:
            st.session_state[f"sel_{k}"] = (points[0]["x"], points[0]["y"])
    ui.show(ui.figure(x, y, title, kind, fmt), key, on_select=keep)
    if f"sel_{key}" in st.session_state:
        a, b = st.session_state[f"sel_{key}"]
        ui.cards([(f"Selected point: {a}", format(b, fmt))], 2)


# ================= pages =================
if page == WHY:
    why.page(DOCS, M, users)

elif page == PAGES[0]:
    st.markdown("#### The problem")
    st.write("Zippto, a 10-minute grocery app, started midnight-to-4 AM delivery in 4 cities 8 weeks ago and removed "
             "the delivery fee for a random half of users. The CFO thinks nights burn cash. Growth says they build a "
             "habit. This dashboard settles it with data.")
    nk = kpis(night, ln[ln.band == NIGHT].store_cost.sum())
    dk = kpis(day, ln[ln.band != NIGHT].store_cost.sum())
    k = kpis(live, ln.store_cost.sum())
    st.error("Verdict: do not continue free night delivery in its current form. Night delivery is not profitable today.")
    ui.cards([("Delivered orders since launch", f"{k['Orders']:,}"), ("GMV", money(k["GMV"])),
              ("Net GMV", money(k["Net GMV"])), ("AOV", money(k["AOV"])),
              ("Night margin / order", money(nk["Margin per order"]), "red"),
              ("Day margin / order", money(dk["Margin per order"])),
              ("Night repeat rate", f"{nk['Repeat rate %']:.2f}%", "blue"),
              ("On-time delivery", f"{k['On-time %']:.2f}%", "amber")])
    a, b = st.columns(2)
    with a:
        ui.show(ui.figure(["Night", "Day"], [nk["Margin per order"], dk["Margin per order"]],
                          "CFO view: margin per order (₹)", fmt=",.2f"), "o_margin")
    with b:
        test = M["tests"]["Night orders per assigned user (primary)"]
        ui.show(ui.figure(["Control", "Free delivery"], [test[1], test[0]],
                          "Growth view: night orders per assigned user", fmt=".3f"), "o_exp")
    st.markdown("#### 🌅 Morning (6 AM to 12 PM) vs 🌙 Night (12 AM to 4 AM), since launch")
    morning = live[live.order_hour.between(6, 11)]
    mk = kpis(morning, 0)
    ui.table(["Measure", "Morning", "Night"], [
        ["Delivered orders", f"{mk['Orders']:,}", f"{nk['Orders']:,}"], ["AOV", money(mk["AOV"]), money(nk["AOV"])],
        ["On-time", f"{mk['On-time %']:.2f}%", f"{nk['On-time %']:.2f}%"],
        ["Margin per order", money(mk["Margin per order"]), money(nk["Margin per order"])]])
    st.caption("Morning is an extra view. The official Night and Day definitions are unchanged.")
    st.markdown("#### Where every requirement is covered")
    ui.table(["Requirement", "What it asks", "Points", "Page"], [
        ["M1", "Data quality", 12, "Core Requirements"], ["M2", "Unit economics", 18, "Core Requirements"],
        ["M3", "12 questions with queries", 20, "12 Questions"], ["M4", "Experiment readout", 20, "Core Requirements"],
        ["M5", "Dashboard with filters and drill-down", 12, "Click & Explore"], ["M6", "CFO memo", 10, "Core Requirements"],
        ["M7", "AI judgment", 8, "Core Requirements"], ["Bonus", "Day behaviour, forecast, ask the data", "+30", "Bonus"]])

elif page == PAGES[1]:
    st.info("Answers are from your report. Night = 00:00 to 04:00 IST; since launch = from 28 September 2026. "
            "Click a point on a chart to see its value.")
    items = answers()
    ui.table(["#", "Question", "Answer"], [[i, q, a] for i, (q, a) in enumerate(items, 1)], "answer_table")
    number = st.selectbox("Open one question", range(1, 13), format_func=lambda i: f"Q{i}. {items[i - 1][0]}")
    question, answer = items[number - 1]
    ui.cards([(f"Q{number}. {question}", answer)], 1)
    by = lambda col: live.groupby(np.where(live.band == NIGHT, "Night", "Day"))[col]
    if number == 1:
        s = orders.groupby("week_no").size()
        detail_chart(s.index.tolist(), s.tolist(), "Delivered orders by week", "q1", "line")
    elif number == 2:
        g = live.groupby("city")[["gmv", "refund"]].sum()
        s = ((g.gmv - g.refund) / 1e7).sort_values(ascending=False)
        detail_chart(s.index.tolist(), s.tolist(), "Net GMV by city (₹ crore)", "q2", fmt=",.2f")
    elif number == 3:
        detail_chart(["Night", "Day"], [100 * len(night) / len(live), 100 * len(day) / len(live)],
                     "Share of orders (%)", "q3", fmt=",.2f")
    elif number in (4, 5, 9):
        if number == 4:
            s, title = by("gmv").mean(), "AOV (₹)"
        elif number == 5:
            s, title = 100 * by("on_time").mean(), "On-time (%)"
        else:
            s, title = 100 * by("refund").sum() / by("gmv").sum(), "Refund rate (% of GMV)"
        detail_chart(s.index.tolist(), s.tolist(), title, f"q{number}", fmt=",.2f")
    elif number == 6:
        detail_chart(["Night", "Day"], [kpis(night, ln[ln.band == NIGHT].store_cost.sum())["Margin per order"],
                                        kpis(day, ln[ln.band != NIGHT].store_cost.sum())["Margin per order"]],
                     "Margin per order (₹)", "q6", fmt=",.2f")
    elif number == 7:
        c = sorted(M["city"], key=lambda r: r["night_margin"])
        detail_chart([r["city"] for r in c], [r["night_margin"] for r in c], "Night margin per order (₹)", "q7", fmt=",.2f")
    elif number == 8:
        count = night.customer_id.value_counts()
        detail_chart(["1 night order", "2 or more"], [int((count == 1).sum()), int((count >= 2).sum())],
                     "Night customers", "q8")
    elif number == 10:
        detail_chart(["Raw rows", "Unique order IDs", "Duplicate rows"], [340249, 336547, 3702], "Duplicate check", "q10")
    elif number == 11:
        detail_chart(["UTC rows", "Rows without zone"], [102224, 238025], "Raw timestamps", "q11")
    else:
        w = M["weekly"]
        fig = go.Figure(go.Scatter(x=[r[0] for r in w], y=[r[3] for r in w], mode="lines+markers+text",
                                   text=[f"{r[3]:.1f}%" for r in w], textposition="top right",
                                   error_y=dict(type="data", symmetric=False, array=[r[5] - r[3] for r in w],
                                                arrayminus=[r[3] - r[4] for r in w])))
        ui.show(ui.style(fig, "Weekly lift with 95% interval (%)"), "q12")
    blocks = section("Complete_Project_Report", f"Q{number}.")
    for b in blocks:
        if b[0] == "p" and b[1].startswith("Interpretation"):
            st.write("**" + b[1] + "**")
    st.markdown("**Query**")
    render([b for b in blocks if b[0] == "code"])

elif page == PAGES[2]:
    tabs = st.tabs(["M1 Data quality", "M2 Unit economics", "M3 Questions", "M4 Experiment",
                    "M5 Dashboard", "M6 CFO memo", "M7 AI judgment"])
    with tabs[0]:
        ui.cards([("Raw rows", "340,249"), ("Clean rows", "335,647"), ("Delivered orders", f"{len(orders):,}"),
                  ("Duplicate rows", "3,702", "amber")])
        ui.show(ui.figure(["Raw", "After exact copies", "After test orders", "After format copies", "Final"],
                          [340249, 339116, 338205, 337190, 335647], "Rows before and after cleaning"), "m1")
        render(DOCS["Data_Quality_Report"][2:])
    with tabs[1]:
        st.markdown("**Margin = 22% × (GMV − discount) + delivery fee − rider − packaging − night store cost**")
        steps = section("Complete_Project_Report", "M2.")
        build = next((b for b in steps if b[0] == "table"), None)
        if build:
            value = {r[0]: float(r[1].replace("₹", "").replace(",", "")) for r in build[2]}
            names = ["Net revenue on goods: 22%", "Plus delivery fees", "Less rider costs", "Less packaging", "Less night store cost"]
            signed = [value[names[0]], value[names[1]], -abs(value[names[2]]), -abs(value[names[3]]), -abs(value[names[4]])]
            fig = go.Figure(go.Waterfall(x=["22% of goods", "Delivery fee", "Rider", "Packaging", "Night stores", "Margin"],
                                         y=signed + [0], measure=["relative"] * 5 + ["total"],
                                         text=[money(v) for v in signed] + [money(sum(signed))], textposition="outside",
                                         increasing_marker_color=ui.TEAL, decreasing_marker_color=ui.RED,
                                         totals_marker_color=ui.BLUE))
            ui.show(ui.style(fig, "Night contribution margin build-up", 430), "m2")
        render(steps)
    with tabs[2]:
        ui.table(["#", "Question", "Answer"], [[i, q, a] for i, (q, a) in enumerate(answers(), 1)])
        st.write("Queries and charts are on the 12 Questions page.")
    with tabs[3]:
        a, b = st.columns(2)
        names = ["Night orders per assigned user (primary)", "Conversion: users with a night order (%)",
                 "Night AOV (₹)", "Night margin per assigned user before store cost (₹)"]
        for i, name in enumerate(names):
            v = M["tests"][name]
            with (a if i % 2 == 0 else b):
                ui.show(ui.figure(["Control", "Free delivery"], [v[1], v[0]], name.replace(" (primary)", ""),
                                  fmt=",.3f"), f"m4_{i}")
        render(section("Complete_Project_Report", "M4."))
    with tabs[4]:
        st.success("The live dashboard is on the Click & Explore page: orders, GMV, AOV, margin per order, repeat rate "
                   "and on-time %, with city, hour band, week and experiment filters and drill-down.")
    with tabs[5]:
        render(section("Complete_Project_Report", "M6."))
    with tabs[6]:
        render([b for b in section("Complete_Project_Report", "M7.") if "Repository link" not in str(b)])

elif page == PAGES[3]:
    st.info("Click a bar or point: the other charts and the cards change. Press Reset to clear.")
    if pick:
        st.success("Selected: " + ", ".join(f"{k} = {v}" for k, v in pick.items()))
        st.button("Clear clicks", on_click=lambda: st.session_state.update(pick={}))
    f, n = filtered()
    if f.empty:
        st.warning("No orders match. Press Reset.")
        st.stop()
    k = kpis(f, 0 if cost_split() else n.store_cost.sum())
    ui.cards([("Orders", f"{k['Orders']:,}"), ("GMV", money(k["GMV"])), ("AOV", money(k["AOV"])),
              ("Margin per order", money(k["Margin per order"]), "red" if k["Margin per order"] < 0 else ""),
              ("Repeat rate", f"{k['Repeat rate %']:.2f}%"), ("On-time", f"{k['On-time %']:.2f}%"),
              ("Net GMV", money(k["Net GMV"])), ("Experiment group", ", ".join(chosen.get("experiment_group") or ["All"]))])
    if cost_split():
        st.caption("Margin is before night store cost while an hour or experiment group is selected.")

    def linked(dim, title, kind="bar"):
        x, _ = filtered(skip=dim)
        s = x.groupby(dim).size()
        ui.show(ui.figure(s.index.tolist(), s.tolist(), title, kind, chosen=pick.get(dim)),
                f"x_{dim}", on_select=clicked, args=(dim,))

    a, b = st.columns(2)
    with a:
        linked("city", "Orders by city")
    with b:
        linked("week_no", "Orders by week", "line")
    linked("order_hour", "Orders by hour")
    linked("store_id", "Orders by store (click a city first to drill down)")
    st.markdown("#### Drill-down table")
    level = "store_id" if "city" in pick else "city"
    rows = [{level: value, **kpis(part, 0 if cost_split() else n[n[level] == value].store_cost.sum())}
            for value, part in f.groupby(level)]
    ui.frame(pd.DataFrame(rows).round(2), "drill_down")

elif page == PAGES[4]:
    f, n = filtered()
    a_, b_ = f[f.band == NIGHT], f[f.band != NIGHT]
    if len(a_) < 2 or len(b_) < 2:
        st.warning("This page needs both night and day orders. Press Reset.")
        st.stop()
    st.markdown("#### 1. Order value: descriptive statistics")
    stats = pd.DataFrame({name: x.gmv.describe() for name, x in [("Night", a_), ("Day", b_)]})
    stats.loc["median"] = [a_.gmv.median(), b_.gmv.median()]
    stats.loc["skew"] = [a_.gmv.skew(), b_.gmv.skew()]
    ui.frame(stats.round(2).rename_axis("Statistic").reset_index(), "descriptive_statistics")
    st.markdown("#### 2. Night minus day, with 95% confidence intervals")
    rows = []
    for label, col, scale in [("AOV (₹)", "gmv", 1), ("On-time (points)", "on_time", 100),
                              ("Margin before store cost (₹)", "order_margin", 1)]:
        x, y = a_[col].astype(float) * scale, b_[col].astype(float) * scale
        d, se = x.mean() - y.mean(), (x.var() / len(x) + y.var() / len(y)) ** .5
        rows.append([label, round(x.mean(), 2), round(y.mean(), 2), round(d, 2), f"{d - 1.96 * se:.2f} to {d + 1.96 * se:.2f}",
                     "Yes" if abs(d) > 1.96 * se else "No"])
    ui.table(["Measure", "Night", "Day", "Difference", "95% interval", "Clear difference"], rows)
    st.caption("Treats orders as independent, so intervals are approximate.")
    st.markdown("#### 3. Distribution of order value")
    edges = np.histogram_bin_edges(f.gmv, bins=30)
    fig = go.Figure()
    for name, x, color in [("Night", a_, ui.BLUE), ("Day", b_, ui.TEAL)]:
        h = np.histogram(x.gmv, bins=edges)[0]
        fig.add_bar(x=(edges[:-1] + edges[1:]) / 2, y=100 * h / len(x), name=name, marker_color=color, opacity=.7)
    fig.update_layout(barmode="overlay")
    ui.show(ui.style(fig, "Share of orders (%) by order value (₹)"), "d_hist")
    st.markdown("#### 4. Weekday and hour heatmap")
    heat = f.pivot_table(index=f.order_date.dt.day_name(), columns="order_hour", values="gmv", aggfunc="count", fill_value=0)
    heat = heat.reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]).dropna(how="all")
    ui.show(ui.style(px.imshow(heat, aspect="auto", color_continuous_scale="Teal"), "Orders by weekday and hour"), "d_heat")
    st.markdown("#### 5. Night store break-even (all night stores since launch)")
    stores = [r for r in M["store"] if r["night_enabled"]]
    per_night = ln.groupby("store_id").date.nunique()
    var = night.groupby("store_id").order_margin.mean()
    rows = []
    for r in stores:
        s = r["store_id"]
        if s not in var or s not in per_night:
            continue
        now = r["night"] / per_night[s]
        need = ln[ln.store_id == s].store_cost.mean() / var[s] if var[s] > 0 else np.nan
        rows.append([s, r["city"], round(now, 1), round(need, 1), round(need - now, 1), round(r["night_margin"], 2)])
    ui.table(["Store", "City", "Night orders per night", "Needed to break even", "Gap", "Night margin/order (₹)"], rows, "break_even")
    ordered = sorted(stores, key=lambda r: r["night_margin"])
    ui.show(ui.figure([r["store_id"] for r in ordered], [r["night_margin"] for r in ordered],
                      "Night margin per order by store (₹)", fmt=",.1f"), "d_store")
    st.markdown("#### 6. Experiment tests")
    ui.table(["Metric", "Free", "Control", "Difference", "95% low", "95% high", "p-value"],
             [[k, *[f"{x:.3f}" for x in v[:5]], "<0.001" if v[5] < .001 else f"{v[5]:.3f}"] for k, v in M["tests"].items()])

elif page == PAGES[5]:
    steps = ["1. The problem", "2. Cleaning decision", "3. How margin was computed", "4. The experiment",
             "5. Could the result be wrong?", "6. Decision"]
    step = st.select_slider("Move through the story", steps)
    st.progress((steps.index(step) + 1) / len(steps))
    if step == steps[0]:
        st.write("CFO: night delivery burns cash. Growth: it builds a habit. We test both with cleaned order data.")
        ui.cards([("Night share of orders", answers()[2][1]), ("Night repeat rate", answers()[7][1])], 2)
    elif step == steps[1]:
        st.write("**Explain this one:** timestamps. Raw values ending in Z are UTC; the others are IST. Matching app and "
                 "legacy copies of the same order differ by 5.5 hours, which proves it. Without conversion, orders would "
                 "fall outside or inside the midnight window wrongly.")
        ui.cards([("UTC rows converted", answers()[10][1]), ("Duplicate rows", answers()[9][1])], 2)
    elif step == steps[2]:
        st.write("Take 22% of GMV after discounts, add the delivery fee, subtract rider cost for that hour and ₹7 "
                 "packaging. Then subtract ₹2,300 for every night store on every night, and divide by delivered orders.")
        ui.cards([("Night / day margin per order", answers()[5][1], "red")], 1)
    elif step == steps[3]:
        st.write("Users were randomly split. We compare every assigned user, including those with no orders.")
        ui.cards([("Orders per user: free / control; lift", answers()[11][1])], 1)
        render(section("Complete_Project_Report", "Randomisation balance"))
    elif step == steps[4]:
        st.write("**Yes, parts of it could be.** Say these plainly:")
        render(section("Complete_Project_Report", "Limitations and uncertainty"))
    else:
        render(section("Complete_Project_Report", "M6."))

elif page == PAGES[6]:
    doc = DOCS["Executive_Summary"]
    render(doc[1:])
    text = ["Zippto Night Owl Analytics: summary", ""]
    text += [b[1] for b in doc if b[0] in ("p", "note")] + [""]
    text += [f"Q{i}. {q}: {a}" for i, (q, a) in enumerate(answers(), 1)]
    st.download_button("Download summary (text)", "\n".join(text), "summary.txt")

elif page == PAGES[7]:
    for name, about in [("Executive_Summary", "All 12 answers, quick read"), ("Complete_Project_Report", "Main submission"),
                        ("Deep_Statistical_Analysis", "City, store and hour detail"),
                        ("Experiment_Analysis_Report", "Free delivery test"), ("Data_Quality_Report", "Cleaning"),
                        ("CFO_Decision_Memo", "One-page decision"), ("Impact_One_Page", "Visual one-pager")]:
        path = HERE / "reports" / f"{name}.pdf"
        ui.cards([(about, name.replace("_", " ") + ("  ✓ Available" if path.exists() else "  ✗ Not generated"))], 1)
        if path.exists():
            content = path.read_bytes()
            st.download_button("Download PDF", content, path.name, "application/pdf", key=f"d_{name}")
            if st.toggle("View here", key=f"v_{name}"):
                try:
                    st.pdf(content, height=700)
                except Exception:
                    st.info('Run: python -m pip install "streamlit[pdf]"')

else:
    one, two, three = st.tabs(["Night users in the day", "4-week forecast", "Ask the data"])
    with one:
        active = pd.Index(live.customer_id.unique())
        per = day.groupby("customer_id").size().reindex(active, fill_value=0)
        is_night = active.isin(night.customer_id)
        ui.show(ui.figure(["Orders at night", "Day only"], [per[is_night].mean(), per[~is_night].mean()],
                          "Average day orders per active customer since launch", fmt=".2f"), "b_day")
        st.caption("A comparison of two groups. It does not prove that night delivery causes extra day orders.")
    with two:
        s = night.groupby("week_no").size()
        if len(s) >= 4:
            x, y = s.index.to_numpy(dtype=float), s.to_numpy(dtype=float)
            slope, start = np.polyfit(x, y, 1)
            spread = 1.96 * np.std(y - (slope * x + start), ddof=2)
            future = np.arange(x.max() + 1, x.max() + 5)
            guess = slope * future + start
            fig = ui.figure(x.astype(int).tolist(), y.tolist(), "Night orders per week: actual and forecast", "line")
            fig.add_scatter(x=future, y=guess, mode="lines+markers+text", text=[f"{v:,.0f}" for v in guess],
                            textposition="top center", name="Forecast", line=dict(dash="dash", color=ui.AMBER))
            ui.show(fig, "b_fc")
            ui.table(["Week", "Forecast", "Low", "High"],
                     [[int(w), f"{g:,.0f}", f"{max(g - spread, 0):,.0f}", f"{g + spread:,.0f}"] for w, g in zip(future, guess)])
            st.caption(f"A straight-line trend from only {len(s)} weeks. Treat it as a rough guide; the range is approximate.")
    with three:
        st.write("Pick a question, or write your own SQL. Tables: orders, store_nights, users.")
        samples = {"Night orders by city": "SELECT city, COUNT(*) AS orders FROM orders WHERE phase='Since launch' AND band='00-04' GROUP BY city ORDER BY orders DESC",
                   "Top 5 stores by GMV": "SELECT store_id, ROUND(SUM(gmv)) AS gmv FROM orders WHERE phase='Since launch' GROUP BY store_id ORDER BY gmv DESC LIMIT 5",
                   "AOV by hour": "SELECT order_hour, ROUND(AVG(gmv),2) AS aov FROM orders WHERE phase='Since launch' GROUP BY order_hour ORDER BY order_hour"}
        pick_q = st.selectbox("Question", list(samples))
        sql = st.text_area("SQL", samples[pick_q], key=f"sql_{pick_q}")
        if st.button("Run"):
            try:
                db = duckdb.connect(config={"enable_external_access": False})
                db.register("orders", orders)
                db.register("store_nights", nights)
                db.register("users", users)
                ui.frame(db.execute(sql).df().head(200), "query_result")
            except Exception as error:
                st.error(f"Query error: {error}")
