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
.brandbar {{ display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: .5rem 1.5rem;
  padding: .4rem 0 1rem; border-bottom: 1px solid var(--line); margin-bottom: 1.1rem; }}
.brand {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; font-size: 1.55rem; color: var(--ink); letter-spacing: -.02em; }}
.brand small {{ font-family: 'Public Sans', sans-serif; font-weight: 500; font-size: .9rem; color: var(--muted); margin-left: .6rem; letter-spacing: 0; }}
.brandmeta {{ display: flex; gap: 1.4rem; color: var(--muted); font-size: .88rem; }}
.brandmeta b {{ color: var(--text); font-weight: 600; }}

/* ---------- sample-data notice ---------- */
.notice {{ background: #FFF6DD; border-left: 4px solid var(--turmeric); border-radius: 6px; padding: .75rem 1rem; margin: 0 0 1.1rem; font-size: .95rem; line-height: 1.5; }}
.notice b {{ color: var(--ink); }}

/* ---------- hero ---------- */
.hero {{ padding: .6rem 0 .2rem; }}
.hero-line {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink);
  font-size: clamp(1.7rem, 3.4vw, 2.5rem); line-height: 1.15; letter-spacing: -.02em; margin: 0 0 .6rem; max-width: 32ch; }}
.hero-meta {{ display: flex; align-items: center; flex-wrap: wrap; gap: .5rem .9rem; color: var(--muted); font-size: .95rem; }}
.chip {{ display: inline-flex; align-items: center; gap: .35rem; padding: .22rem .65rem; border-radius: 999px; font-weight: 600; font-size: .9rem; }}
.chip.up {{ background: var(--rise-bg); color: #0F4A96; }}
.chip.down {{ background: var(--fall-bg); color: var(--fall); }}
.chip.flat {{ background: var(--flat-bg); color: var(--text); }}

.takeaways {{ margin: 1rem 0 0; padding: 0; list-style: none; max-width: 70ch; }}
.takeaways li {{ position: relative; padding: .35rem 0 .35rem 1.15rem; line-height: 1.5; font-size: 1.02rem; }}
.takeaways li::before {{ content: ""; position: absolute; left: 0; top: .95rem; width: 6px; height: 6px; border-radius: 50%; background: var(--turmeric); }}

/* ---------- ledger strip ---------- */
.ledger {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 1.3rem 0 1.4rem; background: var(--card);
  border: 1px solid var(--line); border-radius: 10px; }}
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

/* ---------- controls ---------- */
div[data-testid="stSelectbox"] label p, div[data-testid="stMultiSelect"] label p, div[data-testid="stDateInput"] label p,
div[data-testid="stSegmentedControl"] label p {{ font-weight: 600; color: var(--ink); font-size: .92rem; }}
button[data-baseweb="tab"] {{ font-size: 1rem; padding: .7rem 1rem; }}
button[data-baseweb="tab"] p {{ font-weight: 600; }}
div[data-testid="stTabs"] [data-baseweb="tab-list"] {{ gap: .25rem; border-bottom: 1px solid var(--line); }}

.section-title {{ font-family: 'Bricolage Grotesque', 'Public Sans', sans-serif; font-weight: 700; color: var(--ink); font-size: 1.3rem; margin: .8rem 0 .15rem; letter-spacing: -.01em; }}
.section-note {{ color: var(--muted); margin: 0 0 .6rem; max-width: 75ch; line-height: 1.5; }}
.empty {{ background: var(--card); border: 1px dashed var(--line); border-radius: 10px; padding: 1.4rem 1.2rem; color: var(--muted); }}
.empty b {{ color: var(--ink); }}
"""


def stylesheet() -> str:
    """The `<style>` block for the page."""
    return f"<style>{_CSS}</style>"
