"""Page styling injected once at start-up."""

from __future__ import annotations

from agripulse.ui import palette

_CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700&family=Public+Sans:wght@400;500;600&display=swap');

:root {{
  --ink: {palette.INK};
  --text: {palette.TEXT};
  --muted: {palette.MUTED};
  --line: {palette.LINE};
  --paper: {palette.PAPER};
  --card: {palette.CARD};
  --turmeric: {palette.TURMERIC};
  --rise: {palette.RISE};
  --rise-bg: #E6F0FC;
  --fall: #B5470C;
  --fall-bg: #FDEBDD;
  --flat-bg: #ECEFED;
}}

.stApp {{ background: var(--paper); color: var(--text); font-family: 'Public Sans', system-ui, -apple-system, 'Segoe UI', sans-serif; }}
.stApp p, .stApp label, .stApp li {{ font-family: inherit; }}
header[data-testid="stHeader"] {{ background: transparent; }}
#MainMenu, footer {{ visibility: hidden; }}
.block-container {{ max-width: 1180px; padding: .6rem 1.5rem 4rem; }}
.stApp div[data-testid="stExpander"] details {{ background: var(--card); border-color: var(--line); border-radius: 8px; }}
.stApp div[data-testid="stExpander"] summary p {{ font-weight: 600; color: var(--ink); }}

/* ---------- brand bar ---------- */
.brandbar {{ display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: .5rem 1.5rem;
  padding: .4rem 0 1rem; border-bottom: 1px solid var(--line); margin-bottom: 1.1rem; }}
.brandname {{ display: flex; align-items: center; gap: .75rem; }}
.logo {{ flex: none; }}
.brand {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; font-size: 1.55rem; color: var(--ink); letter-spacing: -.02em; }}
.brand small {{ font-family: 'Public Sans', sans-serif; font-weight: 500; font-size: .9rem; color: var(--muted); margin-left: .6rem; letter-spacing: 0; }}
.brandmeta {{ display: flex; gap: 1.4rem; color: var(--muted); font-size: .88rem; }}
.brandmeta b {{ color: var(--text); font-weight: 600; }}

/* ---------- sample-data notice ---------- */
.notice {{ background: #FFF6DD; border-left: 4px solid var(--turmeric); border-radius: 6px; padding: .75rem 1rem; margin: 0 0 1.1rem; font-size: .95rem; line-height: 1.5; }}
.notice b {{ color: var(--ink); }}

/* ---------- hero ---------- */
.hero-card {{ display: grid; grid-template-columns: minmax(0, 1fr); gap: 1.2rem 2rem; background: var(--card); border: 1px solid var(--line);
  border-radius: 14px; padding: 1.5rem 1.7rem; box-shadow: 0 1px 2px rgba(27,43,87,.05), 0 8px 24px rgba(27,43,87,.05); }}
.hero-card.has-spark {{ grid-template-columns: minmax(0, 1fr) minmax(260px, 340px); align-items: center; }}
.hero-line {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink);
  font-size: clamp(1.6rem, 3.2vw, 2.4rem); line-height: 1.15; letter-spacing: -.02em; margin: 0 0 .7rem; padding: 0; max-width: 26ch; }}
.hero-meta {{ display: flex; align-items: center; flex-wrap: wrap; gap: .5rem .9rem; color: var(--muted); font-size: .95rem; }}
.hero-side {{ min-width: 0; }}
.spark-title {{ color: var(--muted); font-size: .85rem; margin-bottom: .35rem; }}
.spark {{ margin: 0; }}
.spark-plot {{ position: relative; }}
.spark svg {{ display: block; width: 100%; height: 92px; overflow: visible; }}
.spark-dot {{ position: absolute; width: 11px; height: 11px; margin: -5.5px 0 0 -5.5px; border-radius: 50%; background: var(--rise);
  border: 2px solid var(--card); box-shadow: 0 0 0 1px var(--rise); }}
.rangebar {{ position: relative; padding-top: 1.7rem; }}
.rb-label {{ position: absolute; top: 0; transform: translateX(-50%); white-space: nowrap; font-size: .85rem; color: var(--muted); }}
.rb-label b {{ color: var(--ink); font-weight: 600; }}
.rb-track {{ position: relative; height: 8px; border-radius: 99px; background: linear-gradient(90deg, #cfe2f8, #257de0 50%, #f4b48c); }}
.rb-mark {{ position: absolute; top: 50%; width: 16px; height: 16px; margin: -8px 0 0 -8px; border-radius: 50%; background: var(--card);
  border: 3px solid var(--ink); box-shadow: 0 1px 4px rgba(27,43,87,.3); }}
.rb-caps {{ display: flex; justify-content: space-between; gap: .75rem; margin-top: .7rem; color: var(--muted); font-size: .85rem; }}
.rb-caps b {{ color: var(--text); font-weight: 600; }}
.spark figcaption {{ display: flex; justify-content: space-between; gap: .75rem; margin-top: .55rem; color: var(--muted); font-size: .85rem; }}
.spark figcaption b {{ color: var(--text); font-weight: 600; }}
.chip {{ display: inline-flex; align-items: center; gap: .35rem; padding: .22rem .65rem; border-radius: 999px; font-weight: 600; font-size: .9rem; }}
.chip.up {{ background: var(--rise-bg); color: #0F4A96; }}
.chip.down {{ background: var(--fall-bg); color: var(--fall); }}
.chip.flat {{ background: var(--flat-bg); color: var(--text); }}

.takeaways {{ margin: .9rem 0 0; padding: 0; list-style: none; max-width: 70ch; }}
.takeaways li {{ position: relative; padding: .35rem 0 .35rem 1.15rem; line-height: 1.5; font-size: 1.02rem; }}
.takeaways li::before {{ content: ""; position: absolute; left: 0; top: .95rem; width: 6px; height: 6px; border-radius: 50%; background: var(--turmeric); }}

/* ---------- ledger strip ---------- */
.ledger {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 1rem 0 1.6rem; background: var(--card);
  border: 1px solid var(--line); border-radius: 14px; box-shadow: 0 1px 2px rgba(27,43,87,.04); overflow: hidden; }}
.ledger .cell {{ padding: .9rem 1.1rem; border-right: 1px solid var(--line); min-width: 0; }}
.ledger .cell:last-child {{ border-right: 0; }}
.ledger .label {{ color: var(--muted); font-size: .85rem; margin-bottom: .2rem; }}
.ledger .value {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink); font-size: 1.25rem; line-height: 1.25; overflow-wrap: anywhere; }}
.ledger .note {{ color: var(--muted); font-size: .88rem; margin-top: .15rem; }}
@media (max-width: 800px) {{
  .ledger {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .ledger .cell:nth-child(2) {{ border-right: 0; }}
  .ledger .cell:nth-child(-n+2) {{ border-bottom: 1px solid var(--line); }}
}}

.ledger.cols-3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
@media (max-width: 800px) {{
  .ledger.cols-3 {{ grid-template-columns: minmax(0, 1fr); }}
  .ledger.cols-3 .cell {{ border-right: 0; border-bottom: 1px solid var(--line); }}
  .ledger.cols-3 .cell:last-child {{ border-bottom: 0; }}
}}
.lede {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink); font-size: 1.45rem;
  line-height: 1.3; margin: 1.1rem 0 0; letter-spacing: -.01em; }}
.signal {{ background: var(--card); border: 1px solid var(--line); border-left: 4px solid var(--turmeric); border-radius: 10px;
  padding: .8rem 1rem; margin: .2rem 0 1.1rem; line-height: 1.5; color: var(--text); }}
.signal b {{ color: var(--ink); }}
.source-note {{ color: var(--muted); font-size: .85rem; line-height: 1.5; margin: .2rem 0 .8rem; max-width: 80ch; }}

/* ---------- controls ---------- */
div[data-testid="stSelectbox"] label p, div[data-testid="stMultiSelect"] label p, div[data-testid="stDateInput"] label p,
div[data-testid="stSegmentedControl"] label p {{ font-weight: 600; color: var(--ink); font-size: .92rem; }}
button[data-baseweb="tab"] {{ font-size: 1rem; padding: .7rem 1rem; }}
button[data-baseweb="tab"] p {{ font-weight: 600; }}
div[data-testid="stTabs"] [data-baseweb="tab-list"] {{ gap: .25rem; border-bottom: 1px solid var(--line); }}

.section-title {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink); font-size: 1.3rem; margin: .8rem 0 .15rem; letter-spacing: -.01em; }}
.section-note {{ color: var(--muted); margin: 0 0 .6rem; max-width: 75ch; line-height: 1.5; }}
/* ---------- charts, tables, alerts as cards ---------- */
div[data-testid="stPlotlyChart"] {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; overflow: hidden;
  box-shadow: 0 1px 2px rgba(27,43,87,.04); margin: .3rem 0 .9rem; }}
div[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; }}
div[data-testid="stAlert"] {{ border-radius: 12px; }}
div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{ background-color: var(--ink); height: 3px; border-radius: 3px 3px 0 0; }}
button[data-baseweb="tab"][aria-selected="true"] p {{ color: var(--ink); }}

/* ---------- footer ---------- */
.sitefoot {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: .6rem 2rem; margin-top: 2.6rem; padding-top: 1.1rem;
  border-top: 1px solid var(--line); color: var(--muted); font-size: .85rem; line-height: 1.55; }}
.sitefoot > div:first-child {{ max-width: 70ch; }}
.sitefoot b {{ color: var(--text); font-weight: 600; }}

.empty {{ background: var(--card); border: 1px dashed var(--line); border-radius: 10px; padding: 1.4rem 1.2rem; color: var(--muted); }}
.empty b {{ color: var(--ink); }}

/* ---------- phones ---------- */
@media (max-width: 800px) {{
  .hero-card.has-spark {{ grid-template-columns: minmax(0, 1fr); }}
}}
@media (max-width: 640px) {{
  .block-container {{ padding: .3rem .9rem 3rem; }}
  .brandbar {{ padding-bottom: .8rem; margin-bottom: .9rem; gap: .6rem; }}
  .brand {{ font-size: 1.3rem; line-height: 1.15; }}
  .brand small {{ display: block; margin: .1rem 0 0; font-size: .8rem; }}
  .brandmeta {{ gap: 1rem; font-size: .82rem; }}
  .hero-card {{ padding: 1.15rem 1.05rem; border-radius: 12px; }}
  .hero-line {{ font-size: 1.5rem; }}
  .takeaways li {{ font-size: .98rem; }}
  .section-title {{ font-size: 1.15rem; }}
  .lede {{ font-size: 1.2rem; }}
  div[data-testid="stButtonGroup"] [role="radiogroup"] {{ flex-wrap: wrap; gap: 6px; }}
  div[data-testid="stButtonGroup"] button {{ border-radius: 8px !important; margin: 0 !important; }}
  div[data-testid="stButtonGroup"] button[aria-checked="false"] {{ border: 1px solid var(--line) !important; }}
  button[data-baseweb="tab"] {{ padding: .6rem .75rem; font-size: .92rem; }}
  div[data-testid="stPlotlyChart"] {{ border-radius: 12px; }}
  .ledger .cell {{ padding: .75rem .85rem; }}
  .ledger .value {{ font-size: 1.1rem; }}
}}
"""


def stylesheet() -> str:
    """The `<style>` block for the page."""
    return f"<style>{_CSS}</style>"
