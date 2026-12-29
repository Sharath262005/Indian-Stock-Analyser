---
name: trader-news
description: >-
  News Monitor for Indian equities (NSE/BSE, IST) with legacy US mode. Tracks
  breaking headlines across Google News India, Bing News India, and Yahoo
  Finance India RSS for every stock you watch, plus how far each stock has
  moved from yesterday's close (INR). Prints only unseen items newest first in
  IST, tags Indian market catalysts (earnings, rbi_macro, sebi_reg, deal_mna,
  orders, capital, analyst, leadership, risk, halt), and never repeats a story.
  Pass --market us for the original Yahoo US + SEC EDGAR 8-K workflow. Use
  when the user says "any news on RELIANCE", "why is TCS moving", "news on my
  watchlist", "morning briefing", "monitor Indian market news", or after
  /trader-scanner finds setups.
argument-hint: "[tickers] [--market in|us]"
---

# trader-news

A chart can look clean and still gap on quarterly results, a SEBI notice, an
RBI policy move, or a big order win. Before a setup becomes a trade, this
skill fetches headlines for every ticker on your watchlist, shows only what is
new since the last check, and prints today's move vs yesterday's close side by
side.

Default market is **India (`--market in`)** using IST (`UTC+05:30`), `.NS`/`.BO`
symbols, INR (`₹`), and Google/Bing/Yahoo India RSS feeds (SEC EDGAR is skipped
by default unless `--sec` is passed for dual-listed ADRs). Pass `--market us`
for the original US Yahoo RSS + SEC EDGAR 8-K workflow.

Tool in this folder (standard library Python, no API keys):

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py"                                         # watchlist + plan + portfolio
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers RELIANCE.NS TCS.NS --hours 24
python3 "${CLAUDE_SKILL_DIR}/news.py" --tickers INFY.NS --all --json
python3 "${CLAUDE_SKILL_DIR}/news.py" --market us --tickers TSLA NVDA --hours 12
```

## What it reads and writes

| file / feed | what |
| --- | --- |
| `--tickers`, else `trader/watchlist.json` | scanner hits from `trader-scanner` |
| `trader/plan.json` | planned trade (from `trader-exit`, if present) |
| `trader/portfolio.json` | holdings (if present) |
| Google News India RSS | `news.google.com/rss/search` (`hl=en-IN&gl=IN&ceid=IN:en`) |
| Bing News India RSS | `bing.com/news/search?format=rss&mkt=en-IN` |
| Yahoo Finance India RSS | `feeds.finance.yahoo.com/rss/2.0/headline?s=<TICKER>&region=IN&lang=en-IN` |
| Yahoo Finance chart endpoint | last price vs yesterday's close (unofficial, can lag) |
| SEC EDGAR Atom (`--market us` or `--sec`) | optional 8-K/10-Q filings; requires `SEC_USER_AGENT` |
| `trader/state/news.json` | seen story fingerprints (kept 30 days) |

## The rules

- **Headlines are leads, not facts.** Open the source article or official
  NSE/BSE exchange announcement before acting on a headline. Quote the source
  and link it. Never summarize a paywalled story you could not read.
- **Official exchange disclosures beat headlines.** For Indian equities, cross-check
  material events against NSE/BSE corporate announcements when available.
- **Say what it touches.** Every item lists matching tickers and Indian market
  tags: `earnings`, `rbi_macro`, `sebi_reg`, `deal_mna`, `orders`, `capital`,
  `analyst`, `leadership`, `risk`, `halt`.
- **MOVING** marks a stock 3% or more from yesterday's close (`--move-pct`).
  A move with no headline is worth calling out explicitly.
- **No predictions.** Report what was published and how far price moved. Never
  claim what the stock will do next.

## Steps

1. Run `python3 "${CLAUDE_SKILL_DIR}/news.py"`. Exit code `1` means nothing new.
   Use `--all` to include previously seen items, `--json` for structured output,
   and `--dry-run` to leave `trader/state/news.json` unchanged.
2. Read the items that matter first: `earnings`, `sebi_reg`, `rbi_macro`, `risk`,
   `halt`, and any ticker flagged `MOVING`.
3. Write a concise brief per ticker: what happened, publisher and link, price
   move in `₹` and `%`, and why it matters for the chart setup.
4. Keep `.NS`/`.BO` suffixes intact; symbols like `BAJAJ-AUTO.NS` and `M&M.NS`
   are preserved without US `.` to `-` conversion.

## What it never does

- Never invents or embellishes a story, a quote, or a price.
- Never trades on news or recommends buying/selling from a headline.
- Never claims real-time exchange-grade feed latency.
- Never replaces official NSE/BSE corporate filings with third-party RSS alone.

## Safety

Education and tooling, not financial advice. This skill only reads and reports.
Nothing places an order except manual user confirmation in the order flow.
