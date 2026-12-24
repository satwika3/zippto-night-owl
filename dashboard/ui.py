"""Theme, cards, tables and charts shared by every page."""
import html
import plotly.graph_objects as go
import streamlit as st

TEAL, BLUE, RED, AMBER = "#0F9D9A", "#2563EB", "#E5484D", "#F59E0B"
THEMES = {
    "light": {"bg": "#F5F7FB", "card": "#FFFFFF", "text": "#000000", "sub": "#334155", "line": "#D8DEE9", "side": "#0B1F3A"},
    "dark": {"bg": "#0B1220", "card": "#141E31", "text": "#FFFFFF", "sub": "#CBD5E1", "line": "#2B3A55", "side": "#060D1A"},
}


# Delivery rider on a scooter, drawn facing right.
SCOOTER = (
    '<svg viewBox="0 0 110 70" width="96" height="62">'
    '<rect x="6" y="16" width="30" height="24" rx="4" fill="#F59E0B"/><text x="21" y="33" font-size="14" text-anchor="middle" fill="#0B1F3A" font-weight="bold">Z</text>'
    '<path d="M12 46 Q20 38 40 40 L62 50 L76 46 L82 26 L88 26 L94 50 L84 54 L30 54 Z" fill="#0F9D9A"/>'
    '<path d="M50 24 L60 40 L74 42 L72 50" stroke="#2563EB" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M48 24 L52 38" stroke="#E5484D" stroke-width="12" stroke-linecap="round"/><path d="M52 27 L80 29" stroke="#E5484D" stroke-width="5" stroke-linecap="round"/>'
    '<circle cx="50" cy="13" r="9" fill="#2563EB"/><rect x="52" y="10" width="8" height="5" rx="2" fill="#BFE3FF"/>'
    '<g class="wheel"><circle cx="26" cy="56" r="11" fill="#111827" stroke="#94A3B8" stroke-width="3"/><path d="M26 47V65M17 56H35" stroke="#94A3B8" stroke-width="2"/></g>'
    '<g class="wheel"><circle cx="88" cy="56" r="11" fill="#111827" stroke="#94A3B8" stroke-width="3"/><path d="M88 47V65M79 56H97" stroke="#94A3B8" stroke-width="2"/></g>'
    '</svg>')


def theme():
    return THEMES["dark" if st.session_state.get("dark") else "light"]


def css():
    t = theme()
    st.markdown(f"""<style>
.stApp, header[data-testid="stHeader"] {{background:{t['bg']};color:{t['text']}}}
[data-testid="stMain"] :is(h1,h2,h3,h4,p,li,label,summary,span,td,th,small) {{color:{t['text']}}}
[data-testid="stSidebar"] {{background:{t['side']}}}
[data-testid="stSidebar"] :is(h1,h2,h3,p,label,span) {{color:#EEF3FA}}
[data-testid="stSidebar"] [data-baseweb="select"] span, [data-testid="stSidebar"] button p {{color:#000}}
[data-testid="stSidebar"] button {{background:#fff}}
[data-testid="stMain"] :is([data-baseweb="select"]>div,[data-baseweb="input"],textarea,input) {{background:{t['card']}!important;color:{t['text']}!important}}
[data-testid="stMain"] :is(.stButton button,.stDownloadButton button) {{background:{t['card']};border:1px solid {TEAL};border-radius:10px}}
[data-baseweb="popover"] ul {{background:{t['card']}}} [data-baseweb="popover"] li {{color:{t['text']}!important}}
[data-testid="stExpander"] details {{background:{t['card']};border:1px solid {t['line']};border-radius:12px}}
[data-testid="stMain"] pre, [data-testid="stMain"] code {{background:#0F172A!important}}
[data-testid="stMain"] pre span, [data-testid="stMain"] code span {{color:#E2E8F0!important}}
@keyframes up {{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:none}}}}
@keyframes float {{50%{{transform:translateY(-8px) rotate(-6deg)}}}}
.card {{background:{t['card']};border:1px solid {t['line']};border-top:4px solid {TEAL};border-radius:14px;padding:14px 16px;
 margin-bottom:12px;box-shadow:0 4px 14px rgba(0,0,0,.08);animation:up .5s ease both;transition:transform .2s}}
.card:hover {{transform:translateY(-4px)}}
.card .l {{font-size:.82rem;color:{t['sub']}!important;font-weight:600}}
.card .v {{font-size:1.55rem;font-weight:800;color:{t['text']}!important}}
.card.red {{border-top-color:{RED}}} .card.blue {{border-top-color:{BLUE}}} .card.amber {{border-top-color:{AMBER}}}
.hero {{background:linear-gradient(120deg,#0B1F3A,#12506B,#0F9D9A);border-radius:18px;padding:22px 26px;margin-bottom:16px;animation:up .6s ease both}}
[data-testid="stMain"] .hero :is(h1,p,span) {{color:#fff!important;margin:0}}
[data-testid="stAlertContainer"] {{background:{t['card']}!important;border:1px solid {t['line']};border-left:5px solid {TEAL};border-radius:10px}}
[data-testid="stSidebar"] [data-testid="stCheckbox"] label>div:first-of-type {{outline:1px solid #8AA0C0;border-radius:999px}}
.owl {{display:inline-block;animation:float 3s ease-in-out infinite}}
.tbl {{overflow:auto;max-height:460px;border:1px solid {t['line']};border-radius:12px;margin-bottom:12px;animation:up .5s ease both}}
.tbl table {{border-collapse:collapse;width:100%;background:{t['card']}}}
.tbl th {{position:sticky;top:0;background:#0B1F3A;color:#fff!important;text-align:left;padding:8px 10px}}
.tbl td {{padding:7px 10px;border-top:1px solid {t['line']};font-weight:500}}
@keyframes ride {{from{{left:-110px}}to{{left:100%}}}}
@keyframes spin {{to{{transform:rotate(360deg)}}}}
.road {{position:relative;height:66px;overflow:hidden;border-bottom:3px dashed {t['line']};margin-bottom:14px}}
.rider {{position:absolute;left:12px;bottom:0;animation:ride 9s linear infinite}}
.wheel {{transform-box:fill-box;transform-origin:center;animation:spin .6s linear infinite}}
@keyframes fall {{from{{top:-30px;opacity:1}}to{{top:100px;opacity:0}}}}
@keyframes slide {{from{{opacity:0;transform:translateX(-40px)}}to{{opacity:1;transform:none}}}}
@keyframes bob {{50%{{transform:translateY(-6px)}}}}
@keyframes twinkle {{50%{{opacity:.2}}}}
.hero {{position:relative;overflow:hidden}}
.hero::after {{content:"✦　　·　✧　　　·　✦　　·　🌙";position:absolute;top:8px;right:24px;color:#FDE68A;animation:twinkle 2.4s ease-in-out infinite}}
.leak {{position:relative;height:86px;overflow:hidden;border-radius:14px;background:#0B1F3A;text-align:center;padding-top:28px;margin-bottom:12px}}
.leak b {{color:#fff;font-size:1.2rem}} .leak span {{position:absolute;top:-30px;animation:fall 2.8s linear infinite}}
.card.step {{animation:slide .6s ease both}} .card.step .l {{font-size:.98rem;font-weight:500}} .bob {{display:inline-block;animation:bob 1.8s ease-in-out infinite}}
.meter {{background:{t['line']};border-radius:999px;overflow:hidden;margin:4px 0 12px}}
.meter div {{background:linear-gradient(90deg,{RED},{AMBER},{TEAL});color:#fff;font-weight:700;padding:6px 10px;white-space:nowrap;transition:width .6s}}
@media (prefers-reduced-motion:reduce) {{* {{animation:none!important}}}}
</style>""", unsafe_allow_html=True)


def hero(title, subtitle):
    st.markdown(f'<div class="hero"><h1><span class="owl">🦉</span> {title}</h1><p>{subtitle}</p></div>',
                unsafe_allow_html=True)
    st.markdown(f'<div class="road"><div class="rider">{SCOOTER}</div></div>', unsafe_allow_html=True)


def cards(items, per_row=4):
    """items: (label, value) or (label, value, colour class)."""
    for start in range(0, len(items), per_row):
        for box, item in zip(st.columns(per_row), items[start:start + per_row]):
            tone = item[2] if len(item) > 2 else ""
            box.markdown(f'<div class="card {tone}"><div class="l">{html.escape(str(item[0]))}</div>'
                         f'<div class="v">{html.escape(str(item[1]))}</div></div>', unsafe_allow_html=True)


def table(head, rows, name=None):
    def cell(v):
        return html.escape(f"{v:,.2f}" if isinstance(v, float) else str(v))
    top = "".join(f"<th>{cell(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in row) + "</tr>" for row in rows)
    st.markdown(f'<div class="tbl"><table><tr>{top}</tr>{body}</table></div>', unsafe_allow_html=True)
    if name:
        import pandas as pd
        st.download_button(f"Download {name} CSV", pd.DataFrame(rows, columns=head).to_csv(index=False),
                           f"{name}.csv", "text/csv", key=f"csv_{name}")


def frame(df, name=None):
    table(list(df.columns), df.astype(object).values.tolist(), name)


def style(fig, title, height=360):
    """Solid black (or white) text everywhere so values are easy to read."""
    t = theme()
    font = dict(color=t["text"], size=13)
    fig.update_layout(title=dict(text=title, font=dict(color=t["text"], size=16)), height=height, font=font,
                      paper_bgcolor=t["card"], plot_bgcolor=t["card"], margin=dict(l=70, r=20, t=60, b=60),
                      hoverlabel=dict(bgcolor="#000", font=dict(color="#fff", size=14)),
                      legend=dict(font=font, orientation="h"), transition=dict(duration=500))
    fig.update_xaxes(tickfont=font, title_font=font, gridcolor=t["line"], automargin=True)
    fig.update_yaxes(tickfont=font, title_font=font, gridcolor=t["line"], automargin=True)
    return fig


def figure(x, y, title, kind="bar", fmt=",.0f", chosen=None, color=TEAL):
    colors = [RED if v < 0 else AMBER if x_ == chosen else color for x_, v in zip(x, y)]
    labels = [format(v, fmt) for v in y]
    ink = dict(color=theme()["text"], size=12)
    if kind == "line":
        fig = go.Figure(go.Scatter(x=list(x), y=list(y), mode="lines+markers+text", text=labels,
                                   textposition="top center", textfont=ink, line=dict(color=color, width=3),
                                   marker=dict(size=11, color=colors)))
    else:
        fig = go.Figure(go.Bar(x=list(x), y=list(y), text=labels, textposition="outside", textfont=ink,
                               marker_color=colors, cliponaxis=False))
    fig.update_traces(hovertemplate="%{x}<br><b>%{y:,.2f}</b><extra></extra>")
    fig.update_yaxes(rangemode="tozero")
    if not all(isinstance(v, (int, float)) for v in x):
        fig.update_xaxes(type="category")
    return style(fig, title)


def show(fig, key, on_select=None, args=()):
    if on_select:
        st.plotly_chart(fig, width="stretch", theme=None, key=key, selection_mode="points",
                        on_select=lambda: on_select(key, *args))
    else:
        st.plotly_chart(fig, width="stretch", theme=None, key=key)
