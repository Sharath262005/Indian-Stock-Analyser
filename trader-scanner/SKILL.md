---
name: trader-scanner
description: >-
  Chart Scanner for Indian equities (NSE/BSE, IST) with legacy US mode. Scans
  charts for daily setups (20-day closing-high breakout, bull flag, reclaimed
  the 20-day average, oversold, oversold bounce) and intraday opening-range
  breakouts on 5-minute bars, then writes trader/watchlist.json. Builds the
  NSE equity universe from NSE's EQUITY_L.csv (with a curated built-in starter
  fallback) and reads free Yahoo Finance charts (.NS / .BO). Use when the user
  says "scan the market", "find Indian stock setups", "what is breaking out",
  "opening range breakouts", "scan for bull flags", "oversold NSE stocks",
  "pre-market scan", or "build my watchlist".
argument-hint: "[universe | daily | orb] [--at HH:MM] [--market in|us]"
---

# trader-scanner

The Chart Scanner reads free charts and lists the ones that match a technical
rule. A scan is a list of charts that match a rule, not a list of stocks to
buy, and a setup on a chart is not a prediction. Most people who day trade
lose money; the scanner does not change that.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this `SKILL.md` lives).
Default market is **India (`--market in`)** using IST (`UTC+05:30`), NSE/BSE
tickers (`.NS` / `.BO`), INR (`₹`), and NSE regular session hours (`09:15 - 15:30 IST`).
Pass `--market us` to use the original US/NYSE/Nasdaq Trader behavior.

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe                                   # NSE EQUITY_L.csv (or built-in fallback) -> trader/universe.txt
python3 "${CLAUDE_SKILL_DIR}/scan.py" universe --builtin                         # curated liquid NSE starter list (offline-safe)
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily                                      # before 09:15 IST -> trader/watchlist.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" daily --symbols RELIANCE.NS,TCS.NS,INFY.NS # or --watchlist FILE, --limit 200
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb                                        # after 09:35 IST -> trader/watchlist.json
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --at 10:00                             # cut the clock at 10:00 AM IST
python3 "${CLAUDE_SKILL_DIR}/scan.py" orb --watchlist trader/watchlist.json --json
```

Flags: `--market in|us` (default `in`), `--min-price` (default `20` INR for `in`,
`5` USD for `us`), `--min-volume` (daily default `100,000` for `in`, `1,000,000`
for `us`; orb default `0`), `--or-minutes 15`, `--max-confirm 200` (orb stage 2),
`--now "2026-10-19 10:00"` (IST for `in`, NY time for `us`) to pin the clock,
`--offline PATH` to read saved Yahoo/CSV files, `--no-write`, `--show N`, `--json`.
Exit code `0` when the scan found hits, `1` when it found nothing or could not run.

## What it reads and writes

| file | what |
| --- | --- |
| `trader/universe.txt` | written by `universe`: one `SYMBOL\|Name` a line (`RELIANCE.NS\|Reliance Industries Limited`), read by `daily` and `orb` |
| `trader/watchlist.json` | written by `daily` and `orb`: `market`, `mode`, `as_of`, `universe`, `scanned`, `failed`, `hits[]` |
| `trader/config.json` | read by `orb`: `no_entries_after` (default `15:00` IST for `in`, `15:30` ET for `us`) |

## The universe

For India (`--market in`, default):
- `scan.py universe` downloads `EQUITY_L.csv` from `nsearchives.nseindia.com/content/equities/EQUITY_L.csv`, keeps `EQ` series rows (add `--include-be` to also keep `BE`), and outputs `<SYMBOL>.NS|<NAME OF COMPANY>`.
- Because NSE servers may rate-limit or block automated HTTP requests on some networks, `scan.py universe` automatically falls back to `BUILTIN_INDIA_UNIVERSE` (curated liquid NSE stocks) with an explicit warning unless `--strict` is set. Use `--builtin` to generate that starter list directly without network calls.
- Yahoo `.NS` / `.BO` suffixes, `^` indices (`^NSEI`), hyphens (`BAJAJ-AUTO.NS`), and `&` (`M&M.NS`) are preserved intact without `.`→`-` conversion.

For US (`--market us`):
- Uses `nasdaqlisted.txt` and `otherlisted.txt` from Nasdaq Trader and preserves `BRK.B` → `BRK-B` Yahoo conversion.

## The daily scan (before 09:15 IST)

Yahoo's spark endpoint returns daily closes for 20 symbols per request.
Liquidity uses `regularMarketPrice >= --min-price` and `regularMarketVolume >= --min-volume`.
Today's incomplete daily bar is excluded until the market close (`15:30 IST` for India).

| setup | the rule on closes |
| --- | --- |
| `breakout_20d` | last close is above every close of the 20 sessions before it |
| `bull_flag` | up more than 10% over the 10 sessions before the last 5, then the last 5 closes inside a 5% range |
| `reclaim_ma20` | previous close was under its 20-day average, last close is above it |
| `oversold` | RSI 14 (Wilder) under 30 |
| `oversold_bounce` | RSI 14 was under 30 yesterday and today closed up |

Hits are sorted by turnover (`price * volume`), highest first.

## The opening-range breakout scan (during NSE/BSE hours)

For India (`09:15 - 15:30 IST`), the default 15-minute opening range consists of
the `09:15`, `09:20`, and `09:25` five-minute bars (`09:15 AM` to `09:30 AM IST`).
The first completed post-range 5-minute bar closes at **`09:35 AM IST`**.

1. Stage 1: Spark closes of 5-minute bars (20 symbols per request) filter
   candidates where a completed post-range bar closed at or above the highest
   close of the range.
2. Stage 2: Fetches `v8/finance/chart` with real highs and lows for up to
   `--max-confirm` (200) most-traded candidates and records the first completed
   bar closing strictly above the opening-range high.

A chart is usable only when every 5-minute bar from market open (`09:15 IST`)
to the cutoff is present. Null closes and live off-grid ticks are dropped. On
weekends, NSE holidays, before `09:35 AM IST`, after `15:30 PM IST`, or after
`no_entries_after` (`15:00 IST` default), it prints a plain reason and writes nothing.

## Data and limits

- Yahoo Finance endpoints are free, unofficial, and can lag or return HTTP 429.
  `query2` is tried first, `query1` on 429/5xx, with one 5-second retry on 429.
- Partial scans are always reported as partial (`Fetched X of Y charts`).
- Includes NSE 2026 and 2027 trading holiday calendars (including marking
  `2027-10-29` Diwali Laxmi Pujan as closed for regular trading).
- **Downstream skill status:** `/trader-news` and `/trader-entry` are still in
  audit/adaptation for Indian markets; verify symbols and IST handling before
  chaining skills automatically.

## Rules

- Report how many symbols were requested, fetched, usable, and the exact IST/ET timestamp.
- Say "matched a rule", never "a buy", "a winner", or "a good trade".
- Never print P&L, expected returns, or profit figures.
- Treat any hit as stale once price moves on; re-run before acting.

## Safety

- Education and technical screening only, not financial advice (not SEBI-registered investment advice).
- Never claims real-time exchange-grade tick data.
- Does not size, check, or place orders; nothing in this pack places an order unless you explicitly confirm with yes in the order flow.
