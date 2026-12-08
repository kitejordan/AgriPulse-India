# AgriPulse India

Daily wholesale crop prices from Indian mandis, saved as plain CSV files (no database) and shown in a dashboard that anyone can use.

- **Collect:** a GitHub Action fetches the day's prices every night and commits them to this repo. History builds up forever, free.
- **Explore:** a Streamlit dashboard with a plain-language summary, price history, cheapest and costliest places, crop comparison, and Excel/CSV download.
- **Own your data:** every price is a readable CSV in `data/prices/`.

Until the first real update runs, the dashboard shows clearly labelled **sample data** so it is never empty.

## Run it on your computer (Windows)

```powershell
cd $HOME\Desktop\Agro-Bot
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
streamlit run app.py
```

The dashboard opens at http://localhost:8501 with sample data.

## Get real prices

1. Register free at [data.gov.in](https://data.gov.in), open your profile and copy the API key.
2. Copy `.env.example` to `.env` and paste the key after `DATA_GOV_API_KEY=`.
3. Check the key and the feed:
   ```powershell
   python -m agripulse check
   ```
4. Download today's prices into the archive:
   ```powershell
   python -m agripulse fetch
   ```
   Refresh the dashboard. The sample-data notice disappears as soon as real files exist in `data/prices/`.

> **If `check` fails:** data.gov.in's public page for this dataset has said that the API for this resource does not exist. Other projects still use the resource ID, but I could not test it from my side. If it fails, find the current mandi-price resource on data.gov.in and set `AGRIPULSE_RESOURCE_ID` in `.env`. The code adapts to the common field spellings. If the layout is different, `python -m agripulse check` prints the fields the feed returns, and `agripulse/schema.py` has the one table to extend.

## Load history (instead of waiting)

The live feed only shows recent prices, so history from before you started has to come from a bulk file. [CEDA Ashoka's Agmarknet archive](https://agmarknet.ceda.ashoka.edu.in) offers daily market prices as CSV going back to 2001. After downloading a file:

```powershell
python -m agripulse import path\to\file.csv --since 2024-01-01 --commodities "Wheat,Rice,Onion,Tomato,Potato"
```

Keep it bounded. All crops since 2001 would be hundreds of millions of rows, far more than a git repository should hold. A few years of the crops you care about is realistic. The importer streams the file in chunks, cleans it with the same rules as the daily job, and is safe to re-run.

## Publish it (GitHub + free hosting)

1. Create an empty repository on GitHub (no README, no .gitignore), for example `agri-pulse`.
2. In PowerShell, from the project folder:
   ```powershell
   git init -b main
   git add .
   git commit -m "Initial commit: AgriPulse India"
   git remote add origin https://github.com/<your-username>/agri-pulse.git
   git push -u origin main
   ```
3. On GitHub: **Settings > Secrets and variables > Actions > New repository secret**. Name `DATA_GOV_API_KEY`, value your key.
4. **Actions tab > Daily mandi price sync > Run workflow.** After a minute a new commit with `data/prices/...` appears.
5. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, **Create app**, choose the repo, branch `main`, main file `app.py`, and deploy. You get a public link to share.

After that it runs by itself: every night at 9:30 PM IST new prices are committed, and the dashboard picks them up within the hour.

Notes:
- Do not commit `.env`. It is already in `.gitignore`.
- GitHub's scheduled runs can start a few minutes late. That is normal.
- If the nightly job turns red, open it in the Actions tab. The message says whether the key, the network or the feed's layout is the problem. It never prints your key.

## How it fits together

```
app.py                      Streamlit entry point: wiring only
agripulse/
  config.py                 settings from environment variables / .env
  schema.py                 canonical column names, API field aliases
  client.py                 data.gov.in API client (paging, retries, no key in errors)
  transform.py              raw records -> clean rows, with a count of what was dropped
  store.py                  the CSV archive: one file per day, atomic writes, idempotent merges
  pipeline.py               daily sync and bulk CSV import
  repository.py             what the dashboard loads (real archive, else labelled sample data)
  analytics.py              pure maths: snapshot, changes, rankings, seasons, comparisons
  filters.py                crop / place / period selection
  demo.py                   synthetic sample data
  cli.py                    python -m agripulse check | fetch | import | stats | demo
  ui/                       wording, units, charts, styling, tabs, exports
tests/                      unit tests plus end-to-end runs of the real app
.github/workflows/          nightly sync, and tests on every push
```

Design choices worth knowing:

- **One CSV per day, not one big CSV.** `data/prices/2026/2026-12-08.csv`. The feed adds on the order of a megabyte or more each day, so a single file would pass GitHub's 100 MB limit within months. Daily files never conflict, keep git history small, and let the dashboard read only what it needs. They are still plain CSV: open any of them in Excel.
- **Safe to re-run.** Merging the same data twice changes nothing. A rerun on the same day updates that day's file, keyed on state, district, market, crop, variety, grade and date.
- **The "price" is the middle value.** National figures use the median across mandis, so one mistyped price cannot swing the number.
- **Plain language first.** The top of the page says what the price is, whether it is rising, how jumpy it is, and where it is cheapest, before any chart.
- **Swappable source.** The pipeline depends only on a `RecordSource` with a `fetch()` method. A different API or a scraper plugs in without touching storage or the dashboard.

## Developing

```powershell
python -m pytest        # unit tests, an API simulation, and headless runs of the dashboard
ruff check .            # lint
ruff format .           # format
python -m agripulse demo --out $HOME\Desktop\demo-csvs   # write sample CSVs to look at
```

## Ideas for next

- Scrape the Agmarknet portal's date-wise reports to fill the gap between the CEDA archive and today.
- Hindi and other regional-language labels.
- Arrival quantities (not only prices), and price alerts by email or WhatsApp.
- A monthly roll-up job that compacts old daily files if the repository grows large.
- A dark theme (the charts are currently validated for the light theme only).
