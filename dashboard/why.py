"""Why night delivery loses money, and what could get it out of the loss. Figures come from the report results."""
import random

import streamlit as st

import ui


def number(text):
    return float(str(text).replace("₹", "").replace(",", ""))


def lakh(v):
    return f"{'-' if v < 0 else ''}₹{abs(v) / 1e5:,.2f} L"


def steps(items):
    """Cards that slide in one after another."""
    for i, (icon, title, body) in enumerate(items):
        st.markdown(f'<div class="card step" style="animation-delay:{i * .25}s"><div class="v">'
                    f'<span class="bob">{icon}</span> {title}</div><div class="l">{body}</div></div>',
                    unsafe_allow_html=True)


def page(docs, metrics, users):
    table = next(b for b in docs["Complete_Project_Report"]
                 if b[0] == "table" and b[1][0] == "Step (since launch)")
    night = {r[0]: number(r[1]) for r in table[2]}
    day = {r[0]: number(r[2]) for r in table[2]}
    n_orders, d_orders = night["Delivered orders"], day["Delivered orders"]
    goods = night["Net revenue on goods: 22%"]
    fee, rider = night["Plus delivery fees"], abs(night["Less rider costs"])
    pack, store = abs(night["Less packaging"]), abs(night["Less night store cost"])
    before_store = goods + fee - rider - pack
    per, store_per = before_store / n_orders, store / n_orders
    open_stores = [s for s in metrics["store"] if s["night_enabled"]]
    store_nights = store / 2300
    now, need = n_orders / store_nights, 2300 / per

    st.markdown('<div class="leak">' + "".join(
        f'<span style="left:{random.Random(i).randint(2, 96)}%;animation-delay:{i * .35}s">💸</span>'
        for i in range(12)) + '<b>Where is the money going?</b></div>', unsafe_allow_html=True)

    st.subheader("Why night delivery is not profitable")
    ui.cards([("Left per night order before store cost", f"₹{per:,.2f}"),
              ("Store cost per night order", f"₹{store_per:,.2f}", "amber"),
              ("Result per night order", f"-₹{store_per - per:,.2f}", "red")], 3)
    steps([
        ("🏬", "1. Too few orders for the store cost",
         f"A night store averages {now:.1f} orders a night but needs about {need:.1f} to break even. "
         f"Store cost is {lakh(store)}; orders leave only {lakh(before_store)}."),
        ("🛒", "2. Smaller baskets",
         f"Night GMV per order is ₹{night['GMV'] / n_orders:,.0f} against ₹{day['GMV'] / d_orders:,.0f} by day, "
         "so the 22% earns less."),
        ("🛵", "3. Rider cost per order",
         f"₹{rider / n_orders:,.2f} at night against ₹{abs(day['Less rider costs']) / d_orders:,.2f} by day."),
        ("🎟️", "4. Free delivery gives up fees",
         f"Night fee income is ₹{fee / n_orders:,.2f} per order against ₹{day['Plus delivery fees'] / d_orders:,.2f} by day."),
    ])

    st.subheader("How to get out of the loss")
    test = metrics["tests"]["Night margin per assigned user before store cost (₹)"]
    free_users = int((users.experiment_group == "free_delivery").sum())
    gain = (test[1] - test[0]) * free_users
    after_fee = before_store + gain - store
    steps([
        ("✅", "Step 1: end free night delivery",
         f"If free-delivery users behaved like control users, the loss would move from {lakh(before_store - store)} "
         f"to about {lakh(after_fee)}. This helps, but " + ("is not enough alone." if after_fee < 0 else "needs checking.")),
        ("🧺", "Step 2: grow the basket",
         "Test a minimum order value or night combo offers. Each extra ₹10 of GMV after discounts adds ₹2.20 per order."),
        ("📦", "Step 3: get more orders per store",
         f"Keep night service only where a store can reach about {need:.0f} orders a night. Test pooling nearby stores."),
        ("📉", "Step 4: review weekly",
         "Set a margin target before each test. Close night service in stores that stay far below it."),
    ])

    st.subheader("🎮 Try it: what would make night profitable?")
    a, b = st.columns(2)
    basket = a.slider("Extra GMV per order (₹)", 0, 150, 0, 5)
    extra_fee = a.slider("Extra delivery fee per order (₹)", 0, 30, 0, 1)
    growth = b.slider("Change in night orders (%)", -30, 80, 0, 5)
    rider_cut = b.slider("Rider cost saving (%)", 0, 30, 0, 5)
    store_cut = b.slider("Store cost saving (%)", 0, 40, 0, 5)
    orders = n_orders * (1 + growth / 100)
    each = per + .22 * basket + extra_fee + rider / n_orders * rider_cut / 100
    profit = orders * each - store * (1 - store_cut / 100)
    ui.cards([("Night result for the period", lakh(profit), "red" if profit < 0 else ""),
              ("Per night order", f"{'-' if profit < 0 else ''}₹{abs(profit / orders):,.2f}", "red" if profit < 0 else "")], 2)
    filled = min(100, max(3, 100 * orders * each / (store * (1 - store_cut / 100))))
    st.markdown(f'<div class="meter"><div style="width:{filled:.0f}%">{filled:.0f}% of store cost covered</div></div>',
                unsafe_allow_html=True)
    if profit >= 0:
        st.success("This combination reaches break-even or better.")
        st.balloons()
    st.caption("A what-if calculation, not a forecast. It assumes customers do not react to higher fees or "
               "minimum values, and in real life some would order less.")

    st.subheader("Night stores: which lose the most?")
    worst = sorted(open_stores, key=lambda s: s["night_margin"])[:5]
    ui.table(["Store", "City", "Night orders", "Margin per night order (₹)", "Result for the period"],
             [[s["store_id"], s["city"], f"{s['night']:,}", f"{s['night_margin']:.2f}", lakh(s["night_margin"] * s["night"])]
              for s in worst])
    st.caption("Before closing a store, check whether its night customers would stop ordering in the day too.")
