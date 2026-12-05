"""DataOps Studio entry point with exactly two top-level pages."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from streamlit_app.views import control_center, data_analytics


st.set_page_config(
    page_title="DataOps Studio",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    :root { color-scheme: light; }
    .stApp { background: #FBF8FA; color: #302735; }
    [data-testid="stHeader"] { background: #FBF8FA; }
    [data-testid="stSidebar"] { display: none; }
    [data-testid="stMainBlockContainer"] { max-width: 1180px; margin: 0 auto; padding-top: 1.25rem; padding-bottom: 1.5rem; }
    h1, h2, h3, h4 { color: #302735; letter-spacing: -0.025em; }
    p, label, [data-testid="stCaptionContainer"] { color: #6B5F6B; }
    [data-testid="stMetric"] { background: #FFFFFF; border: 1px solid #EDE3E9; padding: .72rem .85rem; border-radius: .75rem; box-shadow: 0 3px 12px rgba(48, 39, 53, .035); }
    div.stButton > button, div.stDownloadButton > button, a[data-testid="stLinkButton"] { min-height: 2.25rem; border-radius: .55rem; border: 1px solid #E2CFD9; background: #FFFFFF; color: #60384F !important; font-weight: 650; }
    div.stButton > button[kind="primary"], div.stButton > button[data-testid="stBaseButton-primary"] { background: #A34F78 !important; border-color: #A34F78 !important; color: #FFFFFF !important; }
    div.stButton > button[kind="primary"] *, div.stButton > button[data-testid="stBaseButton-primary"] * { color: #FFFFFF !important; fill: currentColor !important; stroke: currentColor !important; }
    div.stButton > button:not([kind="primary"]):hover, div.stDownloadButton > button:hover, a[data-testid="stLinkButton"]:hover { border-color: #A34F78; background: #F7EAF0; color: #60384F !important; }
    div.stButton > button[kind="primary"]:hover, div.stButton > button[data-testid="stBaseButton-primary"]:hover { background: #873D63 !important; border-color: #873D63 !important; color: #FFFFFF !important; }
    div.stButton > button[kind="primary"]:hover *, div.stButton > button[data-testid="stBaseButton-primary"]:hover * { color: #FFFFFF !important; fill: currentColor !important; stroke: currentColor !important; }
    div.stButton > button:active, div.stDownloadButton > button:active { filter: brightness(.94); }
    div.stButton > button:focus-visible, div.stDownloadButton > button:focus-visible, a[data-testid="stLinkButton"]:focus-visible { outline: 3px solid #DCC5D6; outline-offset: 2px; }
    div.stButton > button:disabled, div.stButton > button[disabled] { background: #F5F1F4 !important; border-color: #EDE3E9 !important; color: #6B5F6B !important; opacity: 1; }
    div.stButton > button:disabled *, div.stButton > button[disabled] * { color: #6B5F6B !important; fill: currentColor !important; stroke: currentColor !important; }
    [data-testid="stExpander"] { background: #FFFFFF; border: 1px solid #EDE3E9; border-radius: .7rem; }
    [data-testid="stDataFrame"] { background: #FFFFFF; color: #302735; }
    [data-testid="stVerticalBlockBorderWrapper"] { background: #FFFFFF; border-color: #EDE3E9; border-radius: .8rem; box-shadow: 0 3px 12px rgba(48, 39, 53, .035); }
    [data-testid="stNavigation"] { background: #FFFFFF; border: 1px solid #EDE3E9; border-radius: .75rem; padding: .2rem .45rem; box-shadow: 0 2px 10px rgba(48, 39, 53, .035); }
    [data-testid="stNavigation"] a[aria-current="page"] { color: #A34F78; background: #F7EAF0; border-radius: .5rem; }
    [data-baseweb="select"] > div, [data-baseweb="popover"] [role="listbox"] { background: #FFFFFF; color: #302735; border-color: #EDE3E9; }
    [data-testid="stDataFrame"] iframe { color-scheme: light; }
    .studio-brand { display:flex; align-items:center; gap:.65rem; margin:.1rem 0 .65rem; color:#302735; font-weight:750; font-size:1.02rem; }
    .studio-brand-mark { display:inline-flex; align-items:center; justify-content:center; width:2rem; height:2rem; border-radius:.65rem; background:#F7EAF0; color:#A34F78; font-size:.85rem; font-weight:800; }
    .studio-header { display:flex; align-items:flex-end; justify-content:space-between; gap:1rem; margin:.4rem 0 .9rem; }
    .studio-eyebrow { color:#6B5F6B; font-size:.7rem; font-weight:750; text-transform:uppercase; letter-spacing:.11em; margin-bottom:.22rem; }
    .studio-page-title { color:#302735; font-size:1.72rem; line-height:1.1; font-weight:760; letter-spacing:-.04em; }
    .studio-card { background:#FFFFFF; border:1px solid #EDE3E9; border-radius:.78rem; padding:.78rem .85rem; box-shadow:0 3px 12px rgba(48,39,53,.035); min-height:8rem; }
    .studio-card-head { display:flex; align-items:center; gap:.55rem; margin-bottom:.45rem; }
    .studio-icon { display:flex; align-items:center; justify-content:center; width:1.9rem; height:1.9rem; border-radius:.6rem; background:#F7EAF0; color:#A34F78; font-size:.75rem; font-weight:750; flex:0 0 auto; }
    .studio-icon svg { width:1.05rem; height:1.05rem; stroke:currentColor; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
    .studio-card-title { color:#6B5F6B; font-size:.75rem; font-weight:650; }
    .studio-card-value { color:#302735; font-size:1.2rem; font-weight:760; line-height:1.2; }
    .studio-card-meta { color:#6B5F6B; font-size:.7rem; margin:.25rem 0 .38rem; }
    .studio-badge { display:inline-flex; align-items:center; gap:.32rem; border-radius:999px; padding:.2rem .52rem; font-size:.69rem; font-weight:700; }
    .studio-badge-success { background:#E4F3EB; color:#166534; }
    .studio-badge-warning { background:#FFF4E5; color:#B45309; }
    .studio-badge-error { background:#FDECEC; color:#B91C1C; }
    .studio-badge-neutral { background:#F4F0F3; color:#6B5F6B; }
    .studio-panel-title { color:#302735; font-size:.95rem; font-weight:740; margin:0 0 .5rem; }
    .studio-flow { position:relative; display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:.25rem; margin:.5rem 0 .2rem; }
    .studio-step { position:relative; text-align:center; padding:.25rem .45rem; min-width:0; }
    .studio-step:not(:last-child):after { content:''; position:absolute; left:calc(50% + 1.1rem); right:calc(-50% + 1.1rem); top:1.02rem; height:2px; background:#EDE3E9; }
    .studio-step-node { position:relative; z-index:1; display:flex; align-items:center; justify-content:center; width:2rem; height:2rem; margin:0 auto .4rem; border:2px solid #DCC5D6; border-radius:50%; background:#FFFFFF; color:#6B5F6B; font-size:.72rem; font-weight:800; }
    .studio-step-node-success { background:#E4F3EB; border-color:#166534; color:#166534; }
    .studio-step-node-error { background:#FDECEC; border-color:#B91C1C; color:#B91C1C; }
    .studio-step-node-warning { background:#FFF4E5; border-color:#B45309; color:#B45309; }
    .studio-step-label { color:#6B5F6B; font-size:.66rem; margin-bottom:.16rem; }
    .studio-step-name { color:#302735; font-weight:700; font-size:.75rem; line-height:1.18; }
    .studio-step-meta { color:#6B5F6B; font-size:.65rem; margin-top:.2rem; }
    .studio-flow-six { grid-template-columns:repeat(6,minmax(0,1fr)); gap:0; }
    .studio-lab-step { position:relative; text-align:center; padding:.15rem .2rem; min-width:0; }
    .studio-lab-step:not(:last-child):after { content:''; position:absolute; left:calc(50% + .8rem); right:calc(-50% + .8rem); top:.84rem; height:2px; background:#EDE3E9; }
    .studio-lab-node { position:relative; z-index:1; display:flex; align-items:center; justify-content:center; width:1.65rem; height:1.65rem; margin:0 auto .28rem; border:1.5px solid #DCC5D6; border-radius:50%; background:#FFFFFF; color:#6B5F6B; font-size:.65rem; font-weight:800; }
    .studio-lab-node-success { color:#166534; background:#E4F3EB; border-color:#166534; }
    .studio-lab-node-error { color:#B91C1C; background:#FDECEC; border-color:#B91C1C; }
    .studio-lab-node-warning { color:#B45309; background:#FFF4E5; border-color:#B45309; }
    .studio-lab-step-label { color:#302735; font-size:.63rem; font-weight:650; line-height:1.15; }
    .studio-lab-card { background:#FFFFFF; border:1px solid #EDE3E9; border-radius:.78rem; padding:.78rem .85rem; min-height:6.2rem; box-shadow:0 3px 12px rgba(48,39,53,.025); }
    .studio-lab-title { color:#302735; font-weight:730; font-size:.85rem; }
    .studio-lab-copy { color:#6B5F6B; font-size:.71rem; margin-top:.28rem; min-height:2rem; }
    .studio-quality-summary { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.35rem .65rem; margin-top:.55rem; color:#6B5F6B; font-size:.72rem; }
    .studio-quality-summary b { color:#302735; }
    .studio-quality-pass { color:#166534; font-weight:650; }
    .studio-quality-fail { color:#B91C1C; font-weight:650; }
    .studio-quality-run-label { color:#6B5F6B; font-size:.7rem; font-weight:650; margin:.25rem 0; }
    .studio-check-row { display:flex; align-items:center; gap:.6rem; padding:.55rem .2rem; border-bottom:1px solid #EDE3E9; }
    .studio-check-icon { display:flex; align-items:center; justify-content:center; width:1.45rem; height:1.45rem; border-radius:50%; background:#F7EAF0; font-weight:800; }
    .studio-check-name { color:#302735; flex:1 1 auto; font-size:.86rem; }
    .studio-check-badge { border-radius:999px; padding:.18rem .5rem; font-size:.67rem; font-weight:800; }
    [role="dialog"] { color:#302735; }
    .studio-tech-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.35rem .6rem; }
    .studio-tech-row, .studio-stable-row { display:flex; align-items:center; gap:.45rem; min-width:0; padding:.35rem .1rem; border-bottom:1px solid #F4EEF2; }
    .studio-stable-row { grid-column:1 / -1; }
    .studio-tech-icon { display:flex; align-items:center; justify-content:center; width:1.7rem; height:1.7rem; border-radius:.55rem; flex:0 0 auto; color:#A34F78; background:#F7EAF0; }
    .studio-tech-icon svg { width:1rem; height:1rem; stroke:currentColor; fill:none; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; }
    .studio-tech-copy { display:flex; flex-direction:column; min-width:0; flex:1 1 auto; line-height:1.2; }
    .studio-tech-copy strong { color:#302735; font-size:.72rem; }
    .studio-tech-copy span { color:#302735; font-size:.7rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .studio-tech-copy small { color:#6B5F6B; font-size:.62rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .studio-tech-row .studio-badge, .studio-stable-row .studio-badge { font-size:.59rem; padding:.16rem .38rem; }
    .studio-peak { display:flex; flex-direction:column; align-items:flex-start; gap:.18rem; padding:1rem .1rem; }
    .studio-peak-value { color:#A34F78; font-size:2.1rem; line-height:1; font-weight:800; }
    .studio-peak-label { color:#302735; font-size:.78rem; font-weight:650; }
    .studio-peak-meta { color:#6B5F6B; font-size:.72rem; }
    .studio-analytics-title { color:#302735; font-size:.84rem; font-weight:720; margin-bottom:.3rem; }
    [data-testid="stPlotlyChart"] { border-radius:.65rem; overflow:hidden; }
    @media (max-width: 800px) { [data-testid="stMainBlockContainer"] { padding-left:1rem; padding-right:1rem; } .studio-flow { grid-template-columns:repeat(2,minmax(0,1fr)); row-gap:.6rem; } .studio-flow-six { grid-template-columns:repeat(3,minmax(0,1fr)); row-gap:.45rem; } .studio-step:nth-child(2):after { display:none; } .studio-step:nth-child(2) ~ .studio-step:after { display:none; } .studio-card { min-height:7.25rem; } }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="studio-brand"><span class="studio-brand-mark">DO</span><span>DataOps Studio</span><span style="color:#6B5F6B;font-weight:500">/ Reproducible Bike Sharing Pipeline</span></div>', unsafe_allow_html=True)

pages = [
    st.Page(control_center.render, title="DataOps Control Center", url_path="control-center", default=True),
    st.Page(data_analytics.render, title="Data Analytics", url_path="data-analytics"),
]
current_page = st.navigation(pages, position="top")
current_page.run()

