# ValueLens

ValueLens estimates what a listed company is worth and compares that estimate with the price. The verdict — undervalued or overvalued — is on every report, homepage row, and screener row.

Coverage is worldwide. Tickers keep the data source’s exchange suffix (`AAPL`, `NESN.SW`, `7203.T`, `RELIANCE.NS`). This is an independent research prototype. It is not investment advice and it is not affiliated with any former investing site.

Pages read a database. A refresh job is the only thing that calls Yahoo Finance, so a page view does not hit the data source. The provider is an interface (`backend/app/data/provider.py`). `YFinanceProvider` is the adapter used here. A licensed feed can replace it without changing the valuation engine.

## What you can do

- Search with autocomplete across the seeded universe.
- Open a report: grade, fair value, four rating bars, ratios, price chart, description.
- Move the growth and discount sliders. The browser recomputes Growth Price, Stability Price, and the verdict with the same formulas as the server.
- Read fundamentals tabs with a written verdict, a chart, and a color-coded table.
- Browse undervalued and overvalued lists by region.
- Screen with plain-language floors, then sort and page the table. Login required.
- Keep a watchlist and a portfolio. The portfolio grade is value-weighted, and the curve is compared with SPY, DIA, and QQQ.

A sample account is created on startup: `demo@valuelens.app` / `demo1234`. After the core refresh it holds a small starter book.

## Local run

Requirements: Python 3.12 and Node 20+.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m app.jobs.refresh --core
REFRESH_ON_STARTUP=0 .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The first refresh takes a few minutes and fills the core listings (Apple, Nestlé, Toyota, Reliance, and other large names across regions). The database file is `backend/valuelens.db` when you start the process from `backend/`.

```bash
cd frontend
npm ci
node --test lib/valuation.test.mjs
API_INTERNAL_URL=http://127.0.0.1:8000 npm run dev
```

Open http://localhost:3000.

`REFRESH_ON_STARTUP=1` (the default) refreshes the core set in the background only when the valuations table is empty. Set it to `0` after you have already run `--core`, so the API does not start a second download.

Postgres works the same way. Point `DATABASE_URL` at it. `postgres://` and `postgresql://` are rewritten to the psycopg driver. `docker compose up --build` starts Postgres, the API, and the web app.

## Expand the universe

`backend/app/seed/universe.py` seeds a few hundred listings on startup. Only the core set is priced on first boot. To value every seeded company:

```bash
cd backend
.venv/bin/python -m app.jobs.refresh --all
```

To add symbols that are not in the seed file, put one Yahoo symbol per line in a text file and run:

```bash
.venv/bin/python -m app.seed.expand app/seed/example_symbols.txt
```

Or refresh a short list directly:

```bash
.venv/bin/python -m app.jobs.refresh --symbols SAP.DE,SHEL.L,BHP.AX
```

Other job flags:

- `--quotes` updates prices and recomputes valuations, and leaves stored statements in place.
- `--recompute` rebuilds grades from the cache and does not call the network.
- `--edgar` extends US annual history from SEC EDGAR. Set `EDGAR_USER_AGENT` to a string that identifies you. `USE_EDGAR=1` does the same for the scheduled job.

## Railway

Create one project from this GitHub repo with Postgres and three services. Railway’s config file does not follow the root directory, so set the absolute config path on each service. `railway.json` and `railway.toml` in the same folder describe the same API or web deploy. The cron service must point at its own file, or it will start uvicorn.

1. Add the **Postgres** plugin. Reference its `DATABASE_URL` from the API and cron services (`${{Postgres.DATABASE_URL}}`). The app rewrites `postgres://` to the psycopg driver.
2. **API.** Root directory `/backend`. Config file `/backend/railway.json`. Builder Dockerfile (`backend/Dockerfile`). Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Health check `/api/health`. Variables: `DATABASE_URL` (Postgres), `JWT_SECRET` (a long random string; do not leave the dev default), `FRONTEND_ORIGIN` (the public web origin), `REFRESH_ON_STARTUP=1`, `ON_DEMAND_FETCH=1`. Optional: `DEMO_EMAIL`, `DEMO_PASSWORD`, `USE_EDGAR`, `EDGAR_USER_AGENT`.
3. **Web.** Root directory `/frontend`. Config file `/frontend/railway.json`. Builder Dockerfile (`frontend/Dockerfile`). Start `npm start`, which runs `next start -H 0.0.0.0 -p $PORT`. Variable: `API_INTERNAL_URL=http://<api-service>.railway.internal:<api-port>` (the API’s private hostname and `PORT`, no public URL). Generate a public domain for this service only.
4. **Cron.** Root directory `/backend`. Config file `/backend/railway.cron.json` (not `railway.json`). Same Dockerfile. Start `python -m app.jobs.refresh --all`. Schedule `0 6 * * *` (06:00 UTC daily). Restart policy never. Variable: `DATABASE_URL` from Postgres. No health check. This service must not run uvicorn.

Give the web service a public domain. Leave the API private when the browser only talks to the web app.

## Environment

| Variable | Where | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | API, cron | SQLite path or Postgres URL |
| `JWT_SECRET` | API | Signs account tokens |
| `JWT_DAYS` | API | Token lifetime, default 14 |
| `FRONTEND_ORIGIN` | API | Comma-separated browser origins for CORS |
| `REFRESH_ON_STARTUP` | API | `1` fills the core set when no valuations exist |
| `ON_DEMAND_FETCH` | API | `1` caches a symbol the first time its report is opened |
| `USE_EDGAR` | API, cron | `1` merges SEC annuals for US symbols |
| `EDGAR_USER_AGENT` | API, cron | Required by the SEC when EDGAR is on |
| `DEMO_EMAIL`, `DEMO_PASSWORD` | API | Sample account |
| `API_INTERNAL_URL` | Web | API base URL the Next.js server proxies to |

See `.env.example`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest
cd frontend && node --test lib/valuation.test.mjs
```

The frontend valuation module is a direct copy of the growth path, the reverse discounted-cash-flow search, and the stability-price capitalization. The hand example is normalized earnings of 137, debt 50, excess cash 30, a 15% discount, and 10 shares, which prices at 89.333….

## Formula choices

Several steps in the public method were ambiguous. The strings in `backend/app/valuation/notes.py` are what the Help page and `GET /api/methodology` show. The decisions are:

1. **Stability maintenance capex.** The FAQ sets maintenance capex to growth capex minus latest capex, then adds that number to adjusted operating cash flow. That is the same equation as deducting the usual “latest capex minus growth capex.” Capex is stored as a positive outlay. Growth capex is zero when revenue does not rise.
2. **PPE ratio.** “Investment in PPE / revenue” is read as Greenwald’s net PPE-to-sales ratio, not capex intensity. If PPE is missing, growth capex is zero.
3. **Implied growth search.** The archived script searched growth over `[-5, 5]`. In this model growth is a decimal (`0.15` means 15%), so that range makes the fade factors negative. The search is `[-0.90, 1.50]`, and a price outside that range is flagged.
4. **Default growth clamp.** Historical growth is the median of year-over-year rates and overlapping 3, 5, 7, and 10-year compound rates with positive endpoints. Each rate uses the time between period-end dates, so a missing year is not treated as one year. Rates outside −80% to +150% are dropped. The stored default is clamped to ±20%. The slider still runs from −25% to +25%. A blank annual row is not counted as a year on file. The headline uses Growth Price only when equity is reported; otherwise it uses Stability or Book Price, or it says not rated.
5. **Normalized free cash flow.** The latest year is used when it is positive and within 50% of the median of recent positive years. Otherwise the average of recent positive years is used. All-negative history leaves Growth Price blank.
6. **Grade.** The original 0–100 weights were not published. ValueLens uses 60% quality and 40% valuation. Quality averages the four category scores. The valuation slice maps fair/price from 0.70 → 0, 1.00 → 40, and 1.50 → 100. Operating companies blend 70% Growth Price and 30% Stability Price. Financial companies use Book Price only. The badge follows the headline fair value, not the blended grade.
7. **History.** A company is rated from three annual years. Fewer than five years is marked limited history. The older site required five.
8. **Colors.** Margin = fair value / price × 100. Above 130 is undervalued, above 105 is slightly undervalued, above 95 is fairly valued, and 95 or below is overvalued. Slightly undervalued is green, not amber, so lists scan as undervalued. Fairly valued stays amber. Overvalued is red.
9. **Tax and add-backs.** Normalized EBIT is the five-year average EBIT margin times latest revenue, taxed at 38%. Adjusted cash flow adds back 20% of depreciation and amortization, 25% of SG&A, and 25% of R&D. Excess cash is cash above 1% of revenue. Debt in the earnings-power value is interest-bearing debt. Net-current-asset value subtracts all liabilities.
10. **Currency and share class.** Fair values are in the trading currency. London prices quoted in pence (`GBp`) are converted at 100 pence to the pound. If the labeled statement currency makes price-to-book absurd and the unconverted figures look normal, the label is ignored. A share count more than double the traded class (a second class, or an ADR bundle) is scaled so book value matches the quoted shares. Market-cap bands are in US dollars. The price chart uses split-adjusted closes. Year-end price-to-book uses the raw close. When free cash flow is negative and the no-growth value is below zero, the headline uses Book Price if equity per share is positive.
11. **Dividend yield** is computed from the statements (or the dividend rate) divided by price, not from the inconsistent yield field on the quote.

Qualitative bands for cash return on capital, margins, the balance sheet, dividends, and buybacks are documented thresholds in `backend/app/valuation/metrics.py`. They are not a recovered scoring key.
