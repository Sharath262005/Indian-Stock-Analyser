#!/usr/bin/env python3
"""News monitor for trader-news. Standard library only.

Default market is India (`--market in`: NSE/BSE, IST, Google/Bing/Yahoo India RSS).
Pass `--market us` for the original US/NYSE/SEC EDGAR behavior.

    python3 news.py                                         # watchlist + plan + portfolio tickers
    python3 news.py --tickers RELIANCE.NS TCS.NS INFY.NS
    python3 news.py --tickers RELIANCE.NS --all --hours 72  # everything in the last 3 days, seen or not
    python3 news.py --no-moves                              # skip the price line per ticker
    python3 news.py --market us --tickers TSLA NVDA         # original US Yahoo RSS + SEC EDGAR flow

Times print in IST (`--market in`) or New York time ET (`--market us`).
State: trader/state/news.json remembers what you have seen (30 days), so an
item shows once.

Headlines are leads, not facts: open the story before acting, and treat
nothing here as advice.
"""

import argparse
import datetime as _dt
import email.utils
import gzip
import hashlib
import html as _html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

DEFAULT_MARKET = "in"
YAHOO = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=US&lang=en-US"
YAHOO_IN = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=IN&lang=en-IN"
GOOGLE_NEWS_IN = "https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en"
BING_NEWS_IN = "https://www.bing.com/news/search?q=%s&format=rss&mkt=en-IN&setlang=en"
CHART = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=5m"
SEC_FEED = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=%s&type=%s"
            "&dateb=&owner=include&count=%d&output=atom")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
PLACEHOLDER = "you@example.com"
BROWSER_UA = "Mozilla/5.0 (compatible; Indian-Stock-Analyser/1.0; +https://github.com/Sharath262005/Indian-Stock-Analyser)"
KEEP_DAYS = 30
MOVE_PCT = 3.0  # a stock this far from yesterday's close is flagged as moving
IST_DELTA = _dt.timedelta(hours=5, minutes=30)

ITEMS_8K = {
    "1.01": "material agreement", "1.02": "agreement ended", "1.03": "bankruptcy",
    "1.05": "cybersecurity incident", "2.01": "acquisition or sale of assets",
    "2.02": "earnings results", "2.03": "new debt", "2.04": "debt acceleration",
    "2.05": "restructuring costs", "2.06": "impairment", "3.01": "delisting notice",
    "3.02": "unregistered share sale", "3.03": "shareholder rights change",
    "4.01": "auditor change", "4.02": "past financials no longer reliable",
    "5.01": "change in control", "5.02": "director or officer change",
    "5.03": "bylaws or fiscal year change", "5.07": "shareholder vote results",
    "7.01": "Regulation FD disclosure", "8.01": "other events", "9.01": "exhibits",
}
IMPORTANT_ITEMS = {"1.03", "1.05", "2.02", "2.04", "2.06", "3.01", "4.02", "5.01", "5.02"}
KEYWORDS = [
    ("earnings", r"\bearnings\b|\bresults\b|\bEPS\b|\bguidance\b|\bforecast\b"),
    ("analyst", r"\bupgrade[sd]?\b|\bdowngrade[sd]?\b|price target|\boutperform\b|\bunderperform\b"),
    ("legal", r"\blawsuit\b|\bsued\b|\bprobe\b|\binvestigation\b|\bSEC charges\b|\bantitrust\b|\bjudge\b|\bcourt\b"),
    ("deal", r"\bacqui(?:re|res|red|sition)\b|\bmerger\b|\bbuyout\b|\btakeover\b|\bdeal\b"),
    ("capital", r"\bdividend\b|\bbuyback\b|\brepurchase\b|\bstock split\b|\boffering\b"),
    ("people", r"\bCEO\b|\bCFO\b|\bresign|\bsteps down\b|\bappoint"),
    ("risk", r"\brecall\b|\bbankrupt|\bdefault\b|\bdelist|\bhack|\bbreach\b|\boutage\b"),
    ("halt", r"\bhalt(?:s|ed)?\b|\btrading (?:pause|suspen)"),
    ("regulatory", r"\bFDA\b|\bapproval\b|\bapproves\b|\bclinical\b|\bFTC\b|\bDOJ\b"),
    ("macro", r"\bFed\b|\bFOMC\b|\bCPI\b|\binflation\b|\bjobs report\b|\bpayrolls\b|\btariffs?\b|\bfutures\b"),
]
INDIA_NAME_HINTS = {
    "RELIANCE.NS": "Reliance Industries",
    "TCS.NS": "Tata Consultancy Services",
    "HDFCBANK.NS": "HDFC Bank",
    "INFY.NS": "Infosys",
    "ICICIBANK.NS": "ICICI Bank",
    "SBIN.NS": "State Bank of India",
    "BHARTIARTL.NS": "Bharti Airtel",
    "ITC.NS": "ITC Limited",
    "LT.NS": "Larsen & Toubro",
    "BAJFINANCE.NS": "Bajaj Finance",
    "HINDUNILVR.NS": "Hindustan Unilever",
    "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "AXISBANK.NS": "Axis Bank",
    "MARUTI.NS": "Maruti Suzuki",
    "M&M.NS": "Mahindra & Mahindra",
    "SUNPHARMA.NS": "Sun Pharma",
    "WIPRO.NS": "Wipro",
    "HCLTECH.NS": "HCL Technologies",
    "TECHM.NS": "Tech Mahindra",
    "NTPC.NS": "NTPC",
    "TATASTEEL.NS": "Tata Steel",
    "ULTRACEMCO.NS": "UltraTech Cement",
    "ADANIENT.NS": "Adani Enterprises",
    "ADANIPORTS.NS": "Adani Ports",
    "BAJAJ-AUTO.NS": "Bajaj Auto",
    "ETERNAL.NS": "Eternal Zomato",
    "HAL.NS": "Hindustan Aeronautics",
    "BEL.NS": "Bharat Electronics",
    "INDIGO.NS": "IndiGo InterGlobe",
}
INDIA_KEYWORDS = [
    ("earnings", r"\bearnings\b|\bresults\b|\bQ[1-4]\b|\bprofit\b|\brevenue\b|\bEBITDA\b|\bmargin\b|\bEPS\b|\bguidance\b"),
    ("rbi_macro", r"\bRBI\b|\brepo rate\b|\binflation\b|\bCPI\b|\bGDP\b|\bMPC\b|\brupee\b|\bINR\b|\bfiscal\b|\btariffs?\b"),
    ("sebi_reg", r"\bSEBI\b|\bregulat|\bcompliance\b|\bpenalty\b|\bcircular\b|\bexchange notice\b|\bdelist|\bapproval\b"),
    ("deal_mna", r"\bacqui\w*|\bmerger\b|\bjoint venture\b|\bstake\b|\binvestment\b|\bdeal\b|\bbuyout\b|\btakeover\b"),
    ("orders", r"\border\b|\bcontract\b|\btender\b|\bproject\b|\bMoU\b"),
    ("capital", r"\bdividend\b|\bbuyback\b|\brepurchase\b|\bbonus\b|\bstock split\b|\bQIP\b|\bIPO\b|\brights issue\b|\boffering\b"),
    ("analyst", r"\b(?:buy|sell|hold)\s+rating\b|\btarget price\b|\bprice target\b|\bupgrade[sd]?\b|\bdowngrade[sd]?\b|\bbrokerage\b|\boutperform\b|\bunderperform\b"),
    ("leadership", r"\bCEO\b|\bMD\b|\bCFO\b|\bchairman\b|\bresign|\bsteps down\b|\bappoint"),
    ("risk", r"\bfraud\b|\bprobe\b|\binvestigation\b|\blawsuit\b|\bsued\b|\bdefault\b|\bED\b|\btax notice\b|\bslump\b|\bcrash\b|\brecall\b|\bhack\b|\bbreach\b"),
    ("halt", r"\bhalt(?:s|ed)?\b|\bcircuit\b|\btrading (?:pause|suspen)"),
]
NOISE_OPTION_RX = re.compile(r"\b[A-Z]{1,6}\d{6}[CP]\d{8}\b|interactive stock chart", re.I)
NOISE_FOREIGN_RX = re.compile(r"\b(?:TSX|MYX|ASX|LSE):|\b[A-Z]{2,5}\.TO\b", re.I)
NOISE_TAX_TCS_RX = re.compile(r"\bTDS\b.*\bTCS\b|\bTCS\s+Deposits\b", re.I)
SELF_RELIANCE_RX = re.compile(r"\bself[- ]reliance\b", re.I)
RELIANCE_CORP_RX = re.compile(r"\b(?:Reliance Industries|RIL|Jio|Mukesh Ambani|Reliance Retail|Reliance Power)\b", re.I)


class NewsError(Exception):
    pass


# ---------------------------------------------------------------- time

def _nth_sunday(year, month, n):
    d = _dt.date(year, month, 1)
    d += _dt.timedelta(days=(6 - d.weekday()) % 7)
    return d + _dt.timedelta(weeks=n - 1)


def eastern_offset(utc):
    """Hours from UTC for New York: -4 in daylight time, -5 otherwise (US rule since 2007)."""
    y = utc.year
    start = _dt.datetime.combine(_nth_sunday(y, 3, 2), _dt.time(7, 0))   # 2:00 EST
    end = _dt.datetime.combine(_nth_sunday(y, 11, 1), _dt.time(6, 0))    # 2:00 EDT
    naive = utc.replace(tzinfo=None)
    return -4 if start <= naive < end else -5


def to_eastern(utc):
    """Aware or naive UTC -> naive New York wall-clock time."""
    if utc.tzinfo is not None:
        utc = utc.astimezone(_dt.timezone.utc)
    return utc.replace(tzinfo=None) + _dt.timedelta(hours=eastern_offset(utc))


def to_ist(utc):
    """Aware or naive UTC -> naive IST (UTC+05:30) wall-clock time."""
    if utc.tzinfo is not None:
        utc = utc.astimezone(_dt.timezone.utc)
    return utc.replace(tzinfo=None) + IST_DELTA


def to_market_time(utc, market="us"):
    return to_ist(utc) if market == "in" else to_eastern(utc)


def tz_label(market="us"):
    return "IST" if market == "in" else "ET"


# ---------------------------------------------------------------- inputs

def load_json(path):
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return None


def watch_from_files(portfolio="trader/portfolio.json", watchlist="trader/watchlist.json",
                     plan="trader/plan.json"):
    """{ticker: name or None}: the scanner's hits, the planned trade and your holdings."""
    out = {}
    wl = load_json(watchlist) or {}
    for h in wl.get("hits", []):
        sym = h.get("symbol") or h.get("ticker")
        if sym:
            out[sym.upper()] = h.get("name")
    pl = load_json(plan) or {}
    if pl.get("symbol"):
        out.setdefault(pl["symbol"].upper(), pl.get("name"))
    pf = load_json(portfolio) or {}
    for p in pf.get("positions", []):
        sym = p.get("ticker") or p.get("symbol")
        if sym:
            out[sym.upper()] = p.get("name") or out.get(sym.upper())
    return out


def sec_user_agent(cli=None, config="trader/config.json"):
    ua = (cli or os.environ.get("SEC_USER_AGENT") or "").strip()
    if not ua:
        cfg = load_json(config) or {}
        ua = str(cfg.get("sec_user_agent") or "").strip()
    if not ua or "@" not in ua or PLACEHOLDER in ua:
        return None
    return ua


# ---------------------------------------------------------------- fetching

class Fetcher(object):
    def __init__(self, sec_ua=None, offline=None, pause=0.15):
        self.sec_ua = sec_ua
        self.offline = offline
        self.pause = pause
        self._last = 0.0

    def get(self, url, name, sec=False):
        if self.offline:
            path = os.path.join(self.offline, name)
            if not os.path.isfile(path):
                raise NewsError("offline: no file %s" % path)
            with open(path, "rb") as fh:
                return fh.read()
        if sec and not self.sec_ua:
            raise NewsError("no SEC User-Agent set")
        gap = time.time() - self._last
        if gap < self.pause:
            time.sleep(self.pause - gap)
        self._last = time.time()
        headers = {"User-Agent": self.sec_ua if sec else BROWSER_UA, "Accept-Encoding": "gzip"}
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data
        except urllib.error.HTTPError as exc:
            raise NewsError("HTTP %s for %s" % (exc.code, url))
        except urllib.error.URLError as exc:
            raise NewsError("could not reach %s: %s" % (url, exc.reason))


def is_indian_symbol(ticker):
    s = (ticker or "").strip().upper()
    return s.endswith((".NS", ".BO")) or s.startswith("^")


def yahoo_symbol(ticker):
    s = (ticker or "").strip().upper()
    if is_indian_symbol(s):
        return s
    return s.replace(".", "-")


def base_symbol(ticker):
    s = (ticker or "").strip().upper().lstrip("^")
    if s.endswith((".NS", ".BO")):
        return s[:-3]
    return s


def india_feed_specs(ticker, name=None):
    """(source_label, url, offline_filename) list for Indian market RSS feeds."""
    ysym = yahoo_symbol(ticker)
    ysafe = urllib.parse.quote(ysym, safe="^.")
    hint = name or INDIA_NAME_HINTS.get(ysym) or INDIA_NAME_HINTS.get(base_symbol(ticker) + ".NS") or ""
    clean_name = re.sub(r"\b(Limited|Ltd\.?|Corporation|Corp\.?|India)\b", "", hint, flags=re.I).strip()
    base = base_symbol(ticker)
    if clean_name:
        g_term = '"%s"' % clean_name
        b_query = "%s NSE BSE share news India" % clean_name
    else:
        g_term = '"%s"' % (base or ticker)
        b_query = "%s share price NSE BSE India news" % (base or ticker)
    g_query = '%s (NSE OR BSE OR stock OR share OR India) when:14d' % g_term
    return [
        ("Google News India", GOOGLE_NEWS_IN % urllib.parse.quote(g_query), "google-in-%s.xml" % ticker),
        ("Bing News India", BING_NEWS_IN % urllib.parse.quote(b_query), "bing-in-%s.xml" % ticker),
        ("Yahoo Finance India", YAHOO_IN % ysafe, "yahoo-in-%s.xml" % ticker),
    ]


def is_india_noise(item, ticker):
    """Filter obvious false positives seen in live India RSS feeds."""
    hay = "%s %s" % (item.get("title") or "", item.get("summary") or "")
    if NOISE_OPTION_RX.search(hay) or NOISE_FOREIGN_RX.search(hay):
        return True
    base = base_symbol(ticker)
    if base == "RELIANCE" and SELF_RELIANCE_RX.search(hay) and not RELIANCE_CORP_RX.search(hay):
        return True
    if base == "TCS" and NOISE_TAX_TCS_RX.search(hay) and not re.search(r"tata consultancy", hay, re.I):
        return True
    if re.search(r"share price today\s*-\s*.*on nse/bse", item.get("title") or "", re.I):
        return True
    return False


def cik_map(fetcher, state):
    """ticker -> 10-digit CIK, from SEC's company_tickers.json (cached in state)."""
    cached = state.setdefault("ciks", {})
    if cached:
        return cached
    data = json.loads(fetcher.get(TICKERS_URL, "company_tickers.json", sec=True).decode("utf-8"))
    for v in data.values():
        cached.setdefault(v["ticker"].upper().replace("-", "."), str(v["cik_str"]).zfill(10))
    return cached


# ---------------------------------------------------------------- parsing

def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _text(el, name):
    for c in el.iter():
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def _clean_html(text):
    plain = re.sub(r"<[^>]+>", " ", _html.unescape(text or ""))
    return re.sub(r"\s+", " ", plain).strip()


def parse_time(value, assume_ist=False):
    """RFC 822 (RSS) or ISO 8601 (Atom) -> aware UTC datetime, or None."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        d = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        d = None
    if d is None:
        try:
            d = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        tz = _dt.timezone(IST_DELTA) if assume_ist else _dt.timezone.utc
        d = d.replace(tzinfo=tz)
    return d.astimezone(_dt.timezone.utc)


def parse_rss(data, ticker, source="Yahoo Finance"):
    """RSS XML -> items. Handles Yahoo, Google News India, and Bing News India RSS."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise NewsError("RSS for %s is not valid XML: %s" % (ticker, exc))
    out = []
    for it in root.iter("item"):
        title = _text(it, "title")
        if not title:
            continue
        publisher = ""
        if source != "Yahoo Finance":
            publisher = _text(it, "source")
            if publisher and title.endswith(" - " + publisher):
                title = title[:-len(" - " + publisher)].strip()
        summary = _text(it, "description")
        if source != "Yahoo Finance":
            summary = _clean_html(summary)
        link = _text(it, "link")
        guid = _text(it, "guid") or link
        out.append({"id": "rss:" + guid, "source": publisher or source, "kind": "headline",
                    "ticker": ticker, "title": title, "summary": summary,
                    "link": link, "time": parse_time(_text(it, "pubDate"))})
    return out


def parse_sec_atom(data, ticker):
    """EDGAR company filings Atom -> items."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise NewsError("SEC feed for %s is not valid XML: %s" % (ticker, exc))
    company = ""
    for el in root.iter():
        if _local(el.tag) == "conformed-name":
            company = (el.text or "").strip()
            break
    out = []
    for entry in root.iter():
        if _local(entry.tag) != "entry":
            continue
        form = _text(entry, "filing-type")
        acc = _text(entry, "accession-number")
        items = re.findall(r"\d+\.\d+", _text(entry, "items-desc"))
        labels = [ITEMS_8K.get(i, "item " + i) for i in items if i != "9.01"]
        link = ""
        for c in entry.iter():
            if _local(c.tag) == "link":
                link = c.get("href", "")
        title = "%s filed a %s" % (company or ticker, form)
        if labels:
            title += ": " + ", ".join(labels)
        out.append({"id": "sec:" + acc, "source": "SEC EDGAR", "kind": "filing", "form": form,
                    "ticker": ticker, "title": title, "summary": _text(entry, "form-name"),
                    "items": items, "important": bool(set(items) & IMPORTANT_ITEMS),
                    "link": link, "time": parse_time(_text(entry, "updated"))})
    return out


def parse_chart(data, ticker):
    """Yahoo chart JSON -> {"ticker", "price", "prev_close", "pct", "time"} or raise."""
    try:
        doc = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
        meta = doc["chart"]["result"][0]["meta"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise NewsError("chart for %s is not usable" % ticker)
    price = meta.get("regularMarketPrice")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    if not price or not prev:
        raise NewsError("chart for %s has no price" % ticker)
    when = meta.get("regularMarketTime")
    return {"ticker": ticker, "price": round(float(price), 2), "prev_close": round(float(prev), 2),
            "pct": round((float(price) / float(prev) - 1) * 100, 2),
            "time": _dt.datetime.fromtimestamp(when, _dt.timezone.utc) if when else None}


def collect_moves(fetcher, watch, errors=None):
    errors = [] if errors is None else errors
    out = []
    for t in sorted(watch):
        name = "chart-%s.json" % t
        ysym = urllib.parse.quote(yahoo_symbol(t), safe="^.")
        try:
            try:
                data = fetcher.get(CHART % ("query2", ysym), name)
            except NewsError as exc:
                if fetcher.offline or not re.search(r"HTTP (429|5\d\d)", str(exc)):
                    raise
                data = fetcher.get(CHART % ("query1", ysym), name)
            out.append(parse_chart(data, t))
        except NewsError as exc:
            if not (fetcher.offline and "no file" in str(exc)):
                errors.append("price for %s: %s" % (t, exc))
    return out


def mention_patterns(watch, market="us"):
    pats = {}
    for t, name in watch.items():
        if market == "in":
            base = base_symbol(t)
            alts = [r"\(%s\)" % re.escape(t), r"\b%s\b" % re.escape(t),
                    r"\b(?:NSE|BSE)\s*:\s*%s\b" % re.escape(base)]
            if base and len(base) >= 3:
                alts.append(r"\(%s\)" % re.escape(base))
                alts.append(r"\b%s\b" % re.escape(base))
        else:
            alts = [r"\(%s\)" % re.escape(t), r"\$%s\b" % re.escape(t),
                    r"\b(?:NYSE|NASDAQ|Nasdaq)\s*:\s*%s\b" % re.escape(t)]
        if name and len(name) >= 4:
            alts.append(r"\b%s\b" % re.escape(name).replace(r"\ ", r"[\s-]"))
        pats[t] = re.compile("|".join(alts), re.I if market == "in" else 0)
    return pats


def tag(items, watch, market="us"):
    """Which of your tickers each item touches, and why it matters."""
    pats = mention_patterns(watch, market=market)
    kw_list = INDIA_KEYWORDS if market == "in" else KEYWORDS
    for it in items:
        hay = "%s %s" % (it["title"], it.get("summary") or "")
        touches = {it["ticker"]} if it["ticker"] in watch else set()
        for t, rx in pats.items():
            if rx.search(hay):
                touches.add(t)
        it["touches"] = sorted(touches)
        it["tags"] = [label for label, rx in kw_list if re.search(rx, hay, re.I)]
        if it["kind"] == "filing" and "2.02" in it.get("items", []) and "earnings" not in it["tags"]:
            it["tags"].insert(0, "earnings")
    return items


def dedupe(items):
    """One item per story: same id, or same link, or same title the same day."""
    seen, out = {}, []
    for it in items:
        keys = [it["id"], it["link"],
                "%s|%s" % (re.sub(r"\W+", " ", it["title"].lower()).strip(),
                           it["time"].date() if it["time"] else "")]
        hit = next((seen[k] for k in keys if k and k in seen), None)
        if hit is not None:
            for t in it.get("touches", []):
                if t not in hit["touches"]:
                    hit["touches"].append(t)
            hit["touches"].sort()
            continue
        for k in keys:
            if k:
                seen[k] = it
        out.append(it)
    return out


def fingerprint(it):
    return hashlib.sha1(it["id"].encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- the check

def collect(fetcher, watch, state, sec=True, forms=("8-K",), count=10, errors=None, market="us"):
    errors = [] if errors is None else errors
    items = []
    for t in sorted(watch):
        if market == "in":
            got_any = False
            local_errs = []
            for label, url, fname in india_feed_specs(t, watch.get(t)):
                try:
                    parsed = parse_rss(fetcher.get(url, fname), t, source=label)
                    items += [it for it in parsed if not is_india_noise(it, t)]
                    got_any = True
                except NewsError as exc:
                    if not (fetcher.offline and "no file" in str(exc)):
                        local_errs.append("%s for %s: %s" % (label, t, exc))
            if not got_any and not local_errs and fetcher.offline:
                errors.append("headlines for %s: no offline India RSS files found" % t)
            else:
                errors.extend(local_errs)
        else:
            ysym = urllib.parse.quote(yahoo_symbol(t), safe="^.")
            try:
                items += parse_rss(fetcher.get(YAHOO % ysym, "yahoo-%s.xml" % t), t)
            except NewsError as exc:
                errors.append("headlines for %s: %s" % (t, exc))
    if sec:
        try:
            ciks = cik_map(fetcher, state)
        except NewsError as exc:
            errors.append("SEC ticker list: %s" % exc)
            ciks = {}
        for t in sorted(watch):
            cik = ciks.get(t)
            if not cik:
                if ciks:
                    errors.append("no SEC CIK for %s" % t)
                continue
            for form in forms:
                try:
                    data = fetcher.get(SEC_FEED % (cik, form, count),
                                       "sec-%s-%s.xml" % (form, cik), sec=True)
                    items += parse_sec_atom(data, t)
                except NewsError as exc:
                    errors.append("SEC %s for %s: %s" % (form, t, exc))
    return items


def select(items, state, now, hours=48, show_all=False):
    """Items within the window; only unseen ones unless show_all."""
    seen = state.setdefault("seen", {})
    cutoff = now - _dt.timedelta(hours=hours)
    ahead = now + _dt.timedelta(minutes=10)  # a pinned --now: nothing from after it
    out = []
    for it in items:
        if it["time"] is not None and (it["time"] < cutoff or it["time"] > ahead):
            continue
        fp = fingerprint(it)
        it["new"] = fp not in seen
        if it["new"] or show_all:
            out.append(it)
    out.sort(key=lambda i: (i["time"] or now), reverse=True)
    return out


def remember(items, state, now):
    seen = state.setdefault("seen", {})
    stamp = now.isoformat()
    for it in items:
        seen.setdefault(fingerprint(it), stamp)
    cutoff = (now - _dt.timedelta(days=KEEP_DAYS)).isoformat()
    state["seen"] = {k: v for k, v in seen.items() if v >= cutoff}
    state["last_check"] = stamp


def render_moves(moves, move_pct=MOVE_PCT, market="us"):
    out = []
    tz = tz_label(market)
    prefix = "₹" if market == "in" else ""
    sym_w = 14 if market == "in" else 6
    for m in moves:
        flag = "MOVING" if abs(m["pct"]) >= move_pct else ""
        when = (" at %s %s" % (to_market_time(m["time"], market).strftime("%H:%M"), tz)) if m.get("time") else ""
        out.append("%-*s %s%s %+.2f%% vs yesterday's close %s%s%s  %s" % (
            sym_w, m["ticker"], prefix, "{:,.2f}".format(m["price"]), m["pct"],
            prefix, "{:,.2f}".format(m["prev_close"]), when, flag))
    return out


def render(items, errors, now, moves=None, move_pct=MOVE_PCT, market="us"):
    tz = tz_label(market)
    out = render_moves(moves or [], move_pct, market=market)
    if out:
        out.append("")
    if not items:
        out.append("Nothing new.")
    who_w = 14 if market == "in" else 11
    src_w = 19 if market == "in" else 13
    for it in items:
        when = (to_market_time(it["time"], market).strftime("%Y-%m-%d %H:%M ") + tz) if it["time"] else "time unknown"
        mark = "!" if it.get("important") else " "
        who = ",".join(it["touches"]) or it["ticker"]
        out.append("%s %s  %-*s %-*s %s" % (mark, when, who_w, who, src_w, it["source"], it["title"]))
        extra = []
        if it["tags"]:
            extra.append("tags: " + ", ".join(it["tags"]))
        extra.append(it["link"])
        out.append("      " + "  ".join(extra))
    for e in errors:
        out.append("note: %s" % e)
    out.append("Checked %s %s. Headlines are leads, not facts; open the story before acting. "
               "Not financial advice." % (to_market_time(now, market).strftime("%Y-%m-%d %H:%M"), tz))
    return "\n".join(out) + "\n"


def _json_ready(items):
    out = []
    for it in items:
        d = dict(it)
        d["time"] = it["time"].isoformat() if it["time"] else None
        out.append(d)
    return out


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--market", choices=("in", "us"), default=DEFAULT_MARKET,
                    help="market profile: in (NSE/BSE, IST, India RSS, default) or us (Yahoo US + SEC EDGAR, ET)")
    ap.add_argument("--tickers", nargs="*", help="default: watchlist + plan + portfolio")
    ap.add_argument("--portfolio", default="trader/portfolio.json")
    ap.add_argument("--watchlist", default="trader/watchlist.json")
    ap.add_argument("--plan", default="trader/plan.json")
    ap.add_argument("--state", default="trader/state/news.json")
    ap.add_argument("--hours", type=float, default=48, help="ignore items older than this")
    ap.add_argument("--all", action="store_true", help="show seen items too")
    ap.add_argument("--forms", default="8-K", help="SEC forms to watch (us or --sec), comma separated")
    ap.add_argument("--sec", action="store_true", help="(in only) also query SEC EDGAR (for dual-listed ADRs)")
    ap.add_argument("--no-sec", action="store_true", help="headlines only")
    ap.add_argument("--no-moves", action="store_true", help="skip the price line per ticker")
    ap.add_argument("--move-pct", type=float, default=MOVE_PCT, help="flag a move this big (percent)")
    ap.add_argument("--user-agent", help="SEC User-Agent: \"Your Name you@example.com\"")
    ap.add_argument("--config", default="trader/config.json")
    ap.add_argument("--offline", metavar="DIR")
    ap.add_argument("--now", help="ISO time, for reproducible runs")
    ap.add_argument("--dry-run", action="store_true", help="do not update the state file")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    market = args.market
    if args.tickers:
        watch = {t.upper(): None for t in args.tickers}
        known = watch_from_files(args.portfolio, args.watchlist, args.plan)
        watch.update({t: known[t] for t in watch if known.get(t)})
    else:
        watch = watch_from_files(args.portfolio, args.watchlist, args.plan)
    if not watch:
        print("news: no tickers. Pass --tickers, or run /trader-scanner first (it writes "
              "trader/watchlist.json).", file=sys.stderr)
        return 2
    now = (parse_time(args.now, assume_ist=(market == "in"))
           if args.now else _dt.datetime.now(_dt.timezone.utc))
    state = load_json(args.state) or {}
    errors = []
    ua = sec_user_agent(args.user_agent, args.config)
    sec = (not args.no_sec) and (market == "us" or args.sec)
    if sec and not ua and not args.offline:
        errors.append("SEC filings skipped: set sec_user_agent in trader/config.json or "
                      "SEC_USER_AGENT (\"Your Name you@example.com\") to include them")
        sec = False
    fetcher = Fetcher(ua, offline=args.offline)
    forms = [f.strip().upper() for f in args.forms.split(",") if f.strip()]
    items = collect(fetcher, watch, state, sec=sec, forms=forms, errors=errors, market=market)
    items = dedupe(tag(items, watch, market=market))
    shown = select(items, state, now, hours=args.hours, show_all=args.all)
    moves = [] if args.no_moves else collect_moves(fetcher, watch, errors)
    if args.json:
        mv = [dict(m, time=m["time"].isoformat() if m.get("time") else None,
                   moving=abs(m["pct"]) >= args.move_pct) for m in moves]
        print(json.dumps({"market": market, "checked": now.isoformat(), "moves": mv,
                          "items": _json_ready(shown), "notes": errors}, indent=2))
    else:
        sys.stdout.write(render(shown, errors, now, moves, args.move_pct, market=market))
    if not args.dry_run:
        remember(items, state, now)
        folder = os.path.dirname(args.state)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(args.state, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
            fh.write("\n")
    return 0 if any(i["new"] for i in shown) else 1


if __name__ == "__main__":
    sys.exit(main())
