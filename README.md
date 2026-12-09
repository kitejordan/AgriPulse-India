# AgriPulse India

Daily wholesale crop prices from Indian mandis, saved as plain CSV files (no database) and shown in a dashboard that anyone can use.

- **Collect:** a scheduled task on your Windows PC fetches the day's prices every night and pushes them to this repo. History builds up forever, free.
- **Explore:** a Streamlit dashboard with a plain-language summary, price history, cheapest and costliest places, crop comparison, a **Where it grows** tab (official area, production and yield by state since the 1960s), and Excel/CSV download.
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
3. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, **Create app**, choose the repo, branch `main`, main file `app.py`, and deploy. You get a public link to share.

## Keep it updating every night

data.gov.in does not answer connections from GitHub's servers (they are outside India), so the nightly fetch runs **on your own PC** and pushes the new files to GitHub. Streamlit then shows them within the hour.

1. Check the fetch works from your PC once: `python -m agripulse fetch`, then open `data\prices` to see the new CSV.
2. Try the whole job by hand (fetch, commit, push):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\daily_sync.ps1
   ```
3. Schedule it for 9:30 PM every day:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\install_task.ps1
   ```
   If the PC is off at that time, it runs as soon as the PC is on again. Logs are in `logs\`. To stop it: `Unregister-ScheduledTask -TaskName "AgriPulse daily sync" -Confirm:$false`.

Your PC needs to be on and online at some point each day, and `git push` must already work from it (sign in to GitHub once through Git Credential Manager). A day with no run is simply a missing file, never a broken archive, and the next run fetches the then-current prices. The live feed only holds recent prices, so a missed day may stay missing unless a bulk import (see above) covers it.

Notes:
- Do not commit `.env`. It is already in `.gitignore`.
- The `Tests` workflow in `.github/workflows/ci.yml` still runs on GitHub on every push. It needs no key.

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
  supply.py                 area, production and yield by state and year (the Where it grows tab)
  filters.py                crop / place / period selection
  demo.py                   synthetic sample data
  cli.py                    python -m agripulse check | fetch | import | stats | demo
data/reference/             upag_apy.csv.gz: official area and production figures, refreshed once or twice a year
scripts/                    daily_sync.ps1 (fetch + commit + push) and install_task.ps1 (Windows scheduler)
  ui/                       wording, units, charts, styling, tabs, exports
tests/                      unit tests plus end-to-end runs of the real app
.github/workflows/          tests on every push
```

Design choices worth knowing:

- **One CSV per day, not one big CSV.** `data/prices/2026/2026-12-08.csv`. The feed adds on the order of a megabyte or more each day, so a single file would pass GitHub's 100 MB limit within months. Daily files never conflict, keep git history small, and let the dashboard read only what it needs. They are still plain CSV: open any of them in Excel.
- **Places.** Pick a state, then a district, then a mandi. Every place in the archive is listed, even one with no prices for the chosen crop; the page then says what that place does report and where the crop is reported. The Compare places tab draws up to 5 states, districts or mandis against the all-India price. Lines appear from the second day of data.
- **Where it grows.** Official yearly figures (Department of Agriculture and Farmers Welfare, via UPAg) for 31 crops in every state and union territory, split by Kharif, Rabi and Summer, from 1966-67 to the latest final year, plus the first advance estimate for the running season. They live in one small file, `data/reference/upag_apy.csv.gz`, and are **not** a live feed: the numbers only change when the government publishes new estimates, so a refresh at the end of a season or year is enough. Fruit, vegetables and spices are not in this dataset, and the tab says so instead of showing nothing. See `data/reference/README.md` for the file format and how to refresh it.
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
