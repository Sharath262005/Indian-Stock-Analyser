# Indian Stock Analyser

An AI-powered Indian stock market analysis toolkit for NSE and BSE, built with Claude skills and Python.

**Indian Stock Analyser** is an India-focused adaptation of [Day Trader Skill](https://github.com/Jakeschincariol/day-trader-skill) (MIT License). It pairs a live Indian-market web dashboard and REST API (`app.py` and `dashboard.html`) with a modular suite of 11 Claude trading skills (`trader-*`).

> **Current Project Status:** The Indian-market web dashboard (`app.py` + `dashboard.html`) is implemented for NSE/BSE stocks, IST timings, Indian news RSS feeds, Monte Carlo simulation, and SQLite watchlists/notes. The 11 inherited `trader-*` skill directories are undergoing a skill-by-skill technical audit and Indian-market adaptation (see the module status table below).

---

## Key Features

### Implemented Indian Market Web Dashboard (`app.py` + `dashboard.html`)
- **Indian Market Indices & Live Quotes:** Tracks `NIFTY 50` (`^NSEI`), `BSE SENSEX` (`^BSESN`), `NIFTY BANK` (`^NSEBANK`), and `INDIA VIX` (`^INDIAVIX`), plus default NSE large-cap watchlist quotes (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, etc.).
- **NSE & BSE Stock Search:** Resolves company names or tickers (e.g., `Reliance`, `TCS`, `RELIANCE.NS`, `TCS.BO`) via Yahoo Finance India search (`region=IN&lang=en-IN`) with an offline directory fallback (`POPULAR_INDIA_STOCKS`, `CAP_BUCKETS`).
- **IST Session Handling:** Tracks regular NSE/BSE market hours in Indian Standard Time (`09:15 - 15:30 IST`, Monday-Friday) and enforces the 2026-2027 `NSE_HOLIDAYS` list in both `ist_market_status()` and `_next_trading_dates()`.
- **Technical Indicators & Performance:** Computes 20/50/200-day SMAs, Wilder's RSI(14), ATR(14), annualized volatility, 52-week range position, volume ratio vs. 20-day average, and 1W/1M/3M/6M/1Y returns.
- **Monte Carlo Bootstrap Simulation:** Runs historical bootstrap path simulations (`compute_prediction`) across `intraday` (5-minute IST 75-bar sessions, falling back to 5-day daily if unavailable) and `5d`, `10d`, `15d`, or `30d` daily horizons, displaying target-first vs. stop-first probabilities, percentile cones, and ending-price histograms.
- **Suggested NSE Opportunities & Buying/Selling Flow:**
  - `Suggested Stocks` (`/api/india/suggestions`): Quantitative technical + 15-day bootstrap screener across 24 liquid NSE stocks.
  - `Most Bought & Sold` (`/api/india/movers`): High-volume gainer/decliner proxy across Large Cap, Mid Cap, Small Cap, and Penny Stock (< ₹100) NSE buckets for 1-day and 5-day timeframes.
- **Indian Financial News Aggregator (`/api/india/news`):** Pulls Google News India RSS, Bing News India RSS, and Yahoo Finance India RSS, deduplicates stories, tags themes (`earnings`, `rbi_macro`, `sebi_reg`, `deal_mna`, `orders`, `capital`, `analyst`, `leadership`, `risk`), and summarizes sentiment and bullet points.
- **Persistent Watchlist & Per-Stock Notes (`/api/india/watchlist`, `/api/india/stock-notes`):** SQLite-backed (`DB_PATH` / `DATA_DIR` / `/data/analyser.db` / `trader/analyser.db`) storage for buy limits, sell targets, stop losses, planned quantities, and analysis notes, with JSON export/import and 4 UI themes (*Emerald Dark*, *Royal Plum*, *Carbon Slate*, *Daylight Clean*).
- **Health & Connectivity Monitoring (`/healthz`, `/api/india/status`):** Reports uptime, storage path, IST market state, and live upstream reachability probes.

---

## Dashboard Views & Screenshots

The web UI in `dashboard.html` provides 7 tabs:
1. **Stock Details & Forecast** - Indices strip, price/technical snapshot, interactive SVG prediction cone & histogram, per-stock notes, top screened ideas, and stock news.
2. **My Watchlist & Notes** - Saved Indian stocks with live price comparisons against buy limits, sell targets, and stop losses, plus JSON export/import.
3. **Most Bought & Sold** - Volume-weighted gainers/decliners segmented by Large Cap, Mid Cap, Small Cap, and Penny Stocks.
4. **Suggested Stocks** - 15-day technical + Monte Carlo opportunity screener table.
5. **India News** - Searchable Indian business and stock market news digest.
6. **NSE Watchlist** - Quick-click table of default NIFTY large-cap stocks.
7. **System Status** - Server health, SQLite database metrics, and live upstream API probes.

*(Screenshots will be added in `docs/screenshots/` after UI verification.)*

---

## NSE / BSE Market Support

- **NSE symbols:** `.NS` suffix (e.g., `RELIANCE.NS`, `TCS.NS`, `INFY.NS`, `HDFCBANK.NS`, `ETERNAL.NS`, `HAL.NS`)
- **BSE symbols:** `.BO` suffix (e.g., `RELIANCE.BO`, `TCS.BO`)
- **Indices:** `^NSEI` (NIFTY 50), `^BSESN` (BSE SENSEX), `^NSEBANK` (NIFTY BANK), `^INDIAVIX` (INDIA VIX)
- **Session hours:** `09:15 - 15:30 IST` (`UTC+05:30`)
- **Currency:** Indian Rupee (`₹` / `INR`)

---

## Technology Stack

- **Backend:** Python 3.8+ standard library (`http.server`, `urllib`, `sqlite3`, `xml.etree.ElementTree`, `concurrent.futures`, `json`), WSGI-compatible via `gunicorn>=21.2.0` ([requirements.txt](requirements.txt))
- **Frontend:** Vanilla HTML, CSS, JavaScript, and inline SVG charts ([dashboard.html](dashboard.html))
- **Storage:** SQLite (`analyser.db`) + local JSON artifacts in `trader/`
- **Deployment Config:** [Procfile](Procfile) and [render.yaml](render.yaml) (configured for Gunicorn `gthread` worker)

---

## Installation & Usage

### 1. Clone the repository

```bash
git clone https://github.com/Sharath262005/Indian-Stock-Analyser.git
cd Indian-Stock-Analyser
```

### 2. Run the Indian Stock Dashboard locally

Python 3.8+ is required. The local development server uses only the Python standard library:

```bash
python app.py
```

By default, the server starts at `http://127.0.0.1:8000`.

Optional environment variables:
- `PORT` - HTTP listen port (defaults to `8000`; when set, binds to `0.0.0.0`)
- `APP_HOST` - Explicit bind host override
- `DB_PATH` - Custom SQLite database file path
- `DATA_DIR` - Directory for `analyser.db` (if `/data` is writable, `app.py` uses `/data/analyser.db`, else `trader/analyser.db`)

### 3. Production startup (Render / Gunicorn)

```bash
pip install -r requirements.txt
gunicorn --worker-class gthread --workers 1 --threads 16 --timeout 120 --bind 0.0.0.0:${PORT:-8000} app:app
```

### 4. Using as Claude Skills

Copy the `trader-*` directories into your global or project-local Claude skills folder:

```bash
cp -r trader-* ~/.claude/skills/
```

Or copy into `<your-project>/.claude/skills/`.

For India paper-trading defaults (`₹` limits, `IST` hours, `"broker": "paper"`), copy `trader-budget/config.india.example.json` to `trader/config.json`.

> **PowerShell tip:** In Windows PowerShell, wrap symbols containing `&` in double quotes (for example, `python trader-alerts/alerts.py quote RELIANCE.NS "M&M.NS"`).

### 5. Running Offline Tests

```bash
python -m unittest discover -s tests -v
```

*(Run the command above after pulling or modifying files; all 9 India-adapted skills and `app.py` holiday tests passed locally, with `test_root_matches_the_reel` updated to ignore Python's `__pycache__` folder.)*

---

## Individual Skill Modules & Audit Status

The repository includes 11 modular skills inherited from `day-trader-skill`. Below is each module's role and its current adaptation status for Indian markets:

| Skill | Role | Current Status |
| --- | --- | --- |
| `/trader-scanner` | Chart & Opening-Range Breakout (ORB) scanner (`trader-scanner/scan.py`) | **Adapted for India (Verified Offline + Live NSE/Yahoo Daily & 5m ORB)** - Defaults to `--market in` (NSE `EQUITY_L.csv` + `--builtin` starter fallback, IST `09:15-15:30`, 2026-2027 NSE holidays, INR `₹`, `.NS`/`.BO` preserved); supports `--market us` for upstream parity. |
| `/trader-news` | Watchlist news & filing monitor (`trader-news/news.py`) | **Adapted for India (Verified Offline + Live)** - Defaults to `--market in` (Google/Bing/Yahoo India RSS, IST, INR `₹`, SEBI/RBI/NSE/BSE tags, noise filtering, `.NS`/`.BO` preserved, SEC skipped unless `--sec`); supports `--market us` for upstream parity. |
| `/trader-entry` | Bar-by-bar entry trigger watcher (`trader-entry/entry.py`) | **Adapted for India (Verified Offline + Live NSE 5m)** - Defaults to `--market in` (IST `09:15-15:30`, 2026-2027 NSE holidays, INR `₹`, `.NS`/`.BO` preserved, `09:30` OR end, `15:00` cutoff); supports `--market us` for upstream parity. |
| `/trader-exit` | Stop-loss and R-multiple exit planner (`trader-exit/exit.py`) | **Adapted for India (Verified Offline + Live NSE ATR)** - Defaults to `--market in` (IST `09:15-15:30`, 2026-2027 NSE holidays, INR `₹`, `.NS`/`.BO` preserved, `flat_by: 15:15` IST, `₹0.01` rounding); inherits `market` from `entry.json`/`plan.json` and supports `--market us` for upstream parity. |
| `/trader-timemachine` | Monte Carlo & historical pattern replay (`trader-timemachine/timemachine.py`) | **Adapted for India (Verified Offline + Live NSE 60d Replay)** - Defaults to `--market in` (75 five-minute bars, accepts 73-74 bar Yahoo NSE sessions without fabricating missing closing slots, IST `09:15-15:30`, INR `₹`, `.NS`/`.BO`/`&`/`^` preserved); inherits `market` from `plan.json`/`timemachine.json` and supports `--market us` (exact 78 bars, ET) for upstream parity. |
| `/trader-risk` | Pre-trade risk & daily loss gate (`trader-risk/check.py`) | **Adapted for India (Verified Offline)** - Defaults to `--market in` (IST `09:30-15:00` window, 2026-2027 NSE holidays, `₹` limits `*_inr`, `.NS`/`.BO`/`&`/`-` tickers, FINRA `pdt_guard` ignored with warning); inherits `market` from `orders.json` and supports `--market us` for upstream parity. |
| `/trader-budget` | Position sizing calculator (`trader-budget/size.py`) | **Adapted for India (Verified Offline)** - Defaults to `--market in` (INR `₹` limits `*_inr`, whole shares only, `IST`, `config.india.example.json`); inherits `market` from `plan.json`, writes `"market"` into `orders.json` for `/trader-risk`, and supports `--market us` for upstream parity. |
| `/trader-broker` | Manual confirmation & order ticket builder (`trader-broker/ticket.py`) | **Paper Tickets Adapted for India (Verified Offline); Live Brokers US-Only** - Defaults to `--market in` (`₹`, `IST`, `flat_by: 15:15`, `"broker": "paper"` local log only, `.NS`/`.BO`/`&`/`-` in `parse_yes`); live Alpaca/IBKR connectors are US-only (`--market us`) and no Indian broker connector (e.g. Zerodha/Upstox/Dhan) is included. |
| `/trader-alerts` | Price, stop, target, and bell alerts (`trader-alerts/alerts.py`) | **Adapted for India (Verified Offline + Live Clock/Yahoo Quote)** - Defaults to `--market in` (NSE `09:15-15:30 IST`, 2026-2027 NSE holidays, `flat_by: 15:15`, INR `₹`, `.NS`/`.BO`/`^`/`&` preserved, Yahoo only); inherits `market` from `plan.json`/`alerts.json` and supports `--market us` for upstream parity. |
| `/trader-analyst` | Fundamental & earnings analyzer (`trader-analyst/facts.py`) | **US-Only Upstream** - Reads SEC EDGAR XBRL/10-Q/8-K feeds; not applicable to NSE/BSE filings without replacement. |
| `/trader-pelosi` | US Congress STOCK Act PTR tracker (`trader-pelosi/ptr.py`) | **US-Only Upstream** - Reads US House Clerk PTR PDFs; not applicable to Indian markets. |

---

## Data-Source Limitations

- **Not Exchange-Grade Real-Time Data:** Stock prices, intraday 5-minute bars, and search results are fetched from free, unofficial public Yahoo Finance endpoints (`query1`/`query2.finance.yahoo.com`). Data can be delayed, incomplete, temporarily unavailable, or rate-limited (`HTTP 429`). Do not market or rely on this data as real-time NSE/BSE exchange feeds.
- **News Feeds:** Headlines come from public RSS feeds (Google News India, Bing News India, Yahoo Finance India). Automated sentiment tags and bullet summaries are heuristic keyword filters, not verified financial journalism.
- **Market Calendar (`app.py` and CLI skills):** `ist_market_status()`, `_next_trading_dates()`, and the adapted CLI skills enforce the 26-entry 2026-2027 `NSE_HOLIDAYS` calendar (including the `2027-10-29` Diwali Laxmi Pujan special Muhurat notice). Outside 2026-2027, `calendar_known` reports `false` until updated.
- **No Live Indian Broker Execution:** `trader-broker` supports local paper-ticket logging for India (`"broker": "paper"`). Live connectors (Alpaca/IBKR) in this repository are US-only; no Zerodha, Upstox, Dhan, or Angel One integration is included.
- **Plugin Manifest Compatibility (`.claude-plugin/`):** `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` remain aligned with the upstream `day-trader-skill` contract verified by `tests/test_repo.py`. For separate distribution (such as an Agensi free listing), package only the India-adapted skill folders (excluding US-only `trader-analyst` and `trader-pelosi`).
- **Simulations:** The Monte Carlo bootstrap in `app.py` samples from the stock's own recent historical bars; it cannot anticipate earnings shocks, corporate actions, regulatory halts, or macro events.

---

## Credits and Attribution

This project is an India-focused adaptation of [Day Trader Skill](https://github.com/Jakeschincariol/day-trader-skill), originally created by Jake Schincariol and released under the MIT License.

The original project provided the foundation for the trading skills and architecture.
Indian Stock Analyser adds India-specific market support, including NSE/BSE stock coverage, Indian market session handling, market search functionality, Indian news aggregation, and an additional interactive web dashboard.

Original copyright and MIT License notices are retained in accordance with the license.

- **Original project:** https://github.com/Jakeschincariol/day-trader-skill
- **Modified project:** https://github.com/Sharath262005/Indian-Stock-Analyser

---

## License

Released under the **MIT License**. See [LICENSE](LICENSE) for full terms, retaining the original copyright notice of Jake Schincariol alongside copyright for the Indian-market additions.

---

## Financial Risk Disclaimer

**Not Financial Advice.** This software is provided solely for educational, research, and technical-analysis purposes. Nothing in this repository - including screener scores, Monte Carlo probabilities, technical indicators, news summaries, or watchlist tools - constitutes investment advice, a buy/sell recommendation, or a guarantee of future returns. Trading and investing in equities (especially intraday trading) carry substantial risk of financial loss. Always verify market data independently with your broker or official exchange sources and consult a SEBI-registered financial advisor before making investment decisions.
