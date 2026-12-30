#!/usr/bin/env python3
from concurrent.futures import ThreadPoolExecutor
import datetime
import email.utils
import gzip
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import sqlite3
import statistics
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request, urlopen
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
TRADER = ROOT / "trader"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NSE_HOLIDAYS = {
    "2026-01-15": "Municipal Corporation Election - Maharashtra",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
    "2027-01-26": "Republic Day",
    "2027-03-10": "Id-Ul-Fitr (Ramadan Eid)",
    "2027-03-22": "Holi",
    "2027-03-26": "Good Friday",
    "2027-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2027-04-15": "Shri Ram Navami",
    "2027-04-19": "Shri Mahavir Jayanti",
    "2027-05-17": "Bakri Id",
    "2027-06-16": "Muharram",
    "2027-10-29": "Diwali Laxmi Pujan (regular session closed; special Muhurat session)",
}
HOSTS = ("query2", "query1")
SERVER_STARTED_TS = time.time()
SERVER_STARTED_IST = datetime.datetime.now(tz=IST).strftime("%Y-%m-%d %H:%M:%S IST")

# Legacy / local day-trader-skill artifacts
ARTIFACTS = {
    "config": TRADER / "config.json",
    "watchlist": TRADER / "watchlist.json",
    "news": TRADER / "news.json",
    "entry": TRADER / "entry.json",
    "plan": TRADER / "plan.json",
    "timemachine": TRADER / "timemachine.json",
    "orders": TRADER / "orders.json",
    "risk": TRADER / "state" / "risk.json",
    "tickets": TRADER / "tickets.json",
    "broker_state": TRADER / "state" / "broker.json",
    "alerts": TRADER / "alerts.json",
    "alerts_state": TRADER / "state" / "alerts.json",
    "alerts_check": TRADER / "alerts_check.json",
    "prices": TRADER / "prices.json",
    "analyst": TRADER / "analyst.json",
    "metrics": TRADER / "metrics.json",
    "pelosi": TRADER / "pelosi.json",
    "portfolio": TRADER / "portfolio.json",
}

INDIA_INDICES = [
    ("^NSEI", "NIFTY 50"),
    ("^BSESN", "BSE SENSEX"),
    ("^NSEBANK", "NIFTY BANK"),
    ("^INDIAVIX", "INDIA VIX"),
]

DEFAULT_INDIA_WATCHLIST = [
    ("RELIANCE.NS", "Reliance Industries"),
    ("TCS.NS", "Tata Consultancy Services"),
    ("HDFCBANK.NS", "HDFC Bank"),
    ("INFY.NS", "Infosys"),
    ("ICICIBANK.NS", "ICICI Bank"),
    ("SBIN.NS", "State Bank of India"),
    ("BHARTIARTL.NS", "Bharti Airtel"),
    ("ITC.NS", "ITC Limited"),
    ("LT.NS", "Larsen & Toubro"),
    ("BAJFINANCE.NS", "Bajaj Finance"),
]

SUGGESTION_UNIVERSE = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "SBIN.NS",
    "BHARTIARTL.NS", "ITC.NS", "LT.NS", "BAJFINANCE.NS", "MARUTI.NS", "M&M.NS",
    "SUNPHARMA.NS", "TITAN.NS", "WIPRO.NS", "HCLTECH.NS", "NTPC.NS", "TATASTEEL.NS",
    "ULTRACEMCO.NS", "ADANIPORTS.NS", "ASIANPAINT.NS", "ETERNAL.NS", "HAL.NS", "INDIGO.NS",
]

CAP_BUCKETS = [
    ("large", "Large Cap", "Top NSE Blue-Chips (Nifty 50)", [
        ("RELIANCE.NS", "Reliance Industries"),
        ("TCS.NS", "Tata Consultancy Services"),
        ("HDFCBANK.NS", "HDFC Bank"),
        ("INFY.NS", "Infosys"),
        ("ICICIBANK.NS", "ICICI Bank"),
        ("SBIN.NS", "State Bank of India"),
        ("BHARTIARTL.NS", "Bharti Airtel"),
        ("ITC.NS", "ITC Limited"),
        ("LT.NS", "Larsen & Toubro"),
        ("BAJFINANCE.NS", "Bajaj Finance"),
        ("HAL.NS", "Hindustan Aeronautics"),
        ("MARUTI.NS", "Maruti Suzuki"),
    ]),
    ("mid", "Mid Cap", "NSE Midcap Leaders", [
        ("FEDERALBNK.NS", "Federal Bank"),
        ("ASHOKLEY.NS", "Ashok Leyland"),
        ("DIXON.NS", "Dixon Technologies"),
        ("PERSISTENT.NS", "Persistent Systems"),
        ("POLYCAB.NS", "Polycab India"),
        ("INDHOTEL.NS", "Indian Hotels Co"),
        ("MAXHEALTH.NS", "Max Healthcare"),
        ("COFORGE.NS", "Coforge Limited"),
        ("MPHASIS.NS", "Mphasis Limited"),
        ("IDFCFIRSTB.NS", "IDFC First Bank"),
        ("CUMMINSIND.NS", "Cummins India"),
        ("AUBANK.NS", "AU Small Finance Bank"),
    ]),
    ("small", "Small Cap", "NSE Smallcap Movers", [
        ("CDSL.NS", "CDSL India"),
        ("ANGELONE.NS", "Angel One"),
        ("KPITTECH.NS", "KPIT Technologies"),
        ("RAILTEL.NS", "RailTel Corporation"),
        ("BSOFT.NS", "Birlasoft Limited"),
        ("HAPPSTMNDS.NS", "Happiest Minds"),
        ("PNBHOUSING.NS", "PNB Housing Finance"),
        ("IEX.NS", "Indian Energy Exchange"),
        ("NBCC.NS", "NBCC (India)"),
        ("HFCL.NS", "HFCL Limited"),
        ("TANLA.NS", "Tanla Platforms"),
        ("GRANULES.NS", "Granules India"),
    ]),
    ("penny", "Penny Stocks", "Low-Ticket (< ₹100) Liquid NSE", [
        ("IDEA.NS", "Vodafone Idea"),
        ("YESBANK.NS", "Yes Bank"),
        ("SUZLON.NS", "Suzlon Energy"),
        ("RPOWER.NS", "Reliance Power"),
        ("JPPOWER.NS", "Jaiprakash Power"),
        ("GTLINFRA.NS", "GTL Infrastructure"),
        ("SOUTHBANK.NS", "South Indian Bank"),
        ("UCOBANK.NS", "UCO Bank"),
        ("TRIDENT.NS", "Trident Limited"),
        ("DISHTV.NS", "Dish TV India"),
        ("IFCI.NS", "IFCI Limited"),
        ("RTNPOWER.NS", "RattanIndia Power"),
    ]),
]

# Built-in directory for instant matching / fallback if Yahoo search is rate-limited
POPULAR_INDIA_STOCKS = [
    {"symbol": "RELIANCE.NS", "name": "Reliance Industries Limited", "exchange": "NSE", "sector": "Energy"},
    {"symbol": "TCS.NS", "name": "Tata Consultancy Services Limited", "exchange": "NSE", "sector": "IT"},
    {"symbol": "HDFCBANK.NS", "name": "HDFC Bank Limited", "exchange": "NSE", "sector": "Banking"},
    {"symbol": "INFY.NS", "name": "Infosys Limited", "exchange": "NSE", "sector": "IT"},
    {"symbol": "ICICIBANK.NS", "name": "ICICI Bank Limited", "exchange": "NSE", "sector": "Banking"},
    {"symbol": "SBIN.NS", "name": "State Bank of India", "exchange": "NSE", "sector": "Banking"},
    {"symbol": "BHARTIARTL.NS", "name": "Bharti Airtel Limited", "exchange": "NSE", "sector": "Telecom"},
    {"symbol": "ITC.NS", "name": "ITC Limited", "exchange": "NSE", "sector": "FMCG"},
    {"symbol": "LT.NS", "name": "Larsen & Toubro Limited", "exchange": "NSE", "sector": "Infrastructure"},
    {"symbol": "HINDUNILVR.NS", "name": "Hindustan Unilever Limited", "exchange": "NSE", "sector": "FMCG"},
    {"symbol": "KOTAKBANK.NS", "name": "Kotak Mahindra Bank Limited", "exchange": "NSE", "sector": "Banking"},
    {"symbol": "AXISBANK.NS", "name": "Axis Bank Limited", "exchange": "NSE", "sector": "Banking"},
    {"symbol": "BAJFINANCE.NS", "name": "Bajaj Finance Limited", "exchange": "NSE", "sector": "Financials"},
    {"symbol": "MARUTI.NS", "name": "Maruti Suzuki India Limited", "exchange": "NSE", "sector": "Auto"},
    {"symbol": "M&M.NS", "name": "Mahindra & Mahindra Limited", "exchange": "NSE", "sector": "Auto"},
    {"symbol": "SUNPHARMA.NS", "name": "Sun Pharmaceutical Industries Limited", "exchange": "NSE", "sector": "Pharma"},
    {"symbol": "TITAN.NS", "name": "Titan Company Limited", "exchange": "NSE", "sector": "Consumer"},
    {"symbol": "WIPRO.NS", "name": "Wipro Limited", "exchange": "NSE", "sector": "IT"},
    {"symbol": "HCLTECH.NS", "name": "HCL Technologies Limited", "exchange": "NSE", "sector": "IT"},
    {"symbol": "TECHM.NS", "name": "Tech Mahindra Limited", "exchange": "NSE", "sector": "IT"},
    {"symbol": "NTPC.NS", "name": "NTPC Limited", "exchange": "NSE", "sector": "Power"},
    {"symbol": "POWERGRID.NS", "name": "Power Grid Corporation of India Limited", "exchange": "NSE", "sector": "Power"},
    {"symbol": "ONGC.NS", "name": "Oil and Natural Gas Corporation Limited", "exchange": "NSE", "sector": "Energy"},
    {"symbol": "COALINDIA.NS", "name": "Coal India Limited", "exchange": "NSE", "sector": "Mining"},
    {"symbol": "TATASTEEL.NS", "name": "Tata Steel Limited", "exchange": "NSE", "sector": "Metals"},
    {"symbol": "JSWSTEEL.NS", "name": "JSW Steel Limited", "exchange": "NSE", "sector": "Metals"},
    {"symbol": "HINDALCO.NS", "name": "Hindalco Industries Limited", "exchange": "NSE", "sector": "Metals"},
    {"symbol": "ULTRACEMCO.NS", "name": "UltraTech Cement Limited", "exchange": "NSE", "sector": "Cement"},
    {"symbol": "ASIANPAINT.NS", "name": "Asian Paints Limited", "exchange": "NSE", "sector": "Consumer"},
    {"symbol": "ADANIENT.NS", "name": "Adani Enterprises Limited", "exchange": "NSE", "sector": "Conglomerate"},
    {"symbol": "ADANIPORTS.NS", "name": "Adani Ports and Special Economic Zone Limited", "exchange": "NSE", "sector": "Infrastructure"},
    {"symbol": "BAJAJ-AUTO.NS", "name": "Bajaj Auto Limited", "exchange": "NSE", "sector": "Auto"},
    {"symbol": "HEROMOTOCO.NS", "name": "Hero MotoCorp Limited", "exchange": "NSE", "sector": "Auto"},
    {"symbol": "EICHERMOT.NS", "name": "Eicher Motors Limited", "exchange": "NSE", "sector": "Auto"},
    {"symbol": "DRREDDY.NS", "name": "Dr. Reddy's Laboratories Limited", "exchange": "NSE", "sector": "Pharma"},
    {"symbol": "CIPLA.NS", "name": "Cipla Limited", "exchange": "NSE", "sector": "Pharma"},
    {"symbol": "APOLLOHOSP.NS", "name": "Apollo Hospitals Enterprise Limited", "exchange": "NSE", "sector": "Healthcare"},
    {"symbol": "NESTLEIND.NS", "name": "Nestle India Limited", "exchange": "NSE", "sector": "FMCG"},
    {"symbol": "DMART.NS", "name": "Avenue Supermarts Limited (DMart)", "exchange": "NSE", "sector": "Retail"},
    {"symbol": "TRENT.NS", "name": "Trent Limited", "exchange": "NSE", "sector": "Retail"},
    {"symbol": "ETERNAL.NS", "name": "Eternal Limited (Zomato)", "exchange": "NSE", "sector": "Tech / Food"},
    {"symbol": "PAYTM.NS", "name": "One 97 Communications Limited (Paytm)", "exchange": "NSE", "sector": "Fintech"},
    {"symbol": "HAL.NS", "name": "Hindustan Aeronautics Limited", "exchange": "NSE", "sector": "Defence"},
    {"symbol": "BEL.NS", "name": "Bharat Electronics Limited", "exchange": "NSE", "sector": "Defence"},
    {"symbol": "INDIGO.NS", "name": "InterGlobe Aviation Limited (IndiGo)", "exchange": "NSE", "sector": "Aviation"},
    {"symbol": "RELIANCE.BO", "name": "Reliance Industries Limited (BSE)", "exchange": "BSE", "sector": "Energy"},
    {"symbol": "TCS.BO", "name": "Tata Consultancy Services Limited (BSE)", "exchange": "BSE", "sector": "IT"},
]

INDIA_NEWS_TAGS = [
    ("earnings", r"\bearnings\b|\bresults\b|\bQ[1-4]\b|\bprofit\b|\brevenue\b|\bEBITDA\b|\bmargin\b"),
    ("rbi_macro", r"\bRBI\b|\brepo rate\b|\binflation\b|\bGDP\b|\bMPC\b|\brupee\b|\bINR\b|\bfiscal\b"),
    ("sebi_reg", r"\bSEBI\b|\bNSE\b|\bBSE\b|\bregulat|\bcompliance\b|\bpenalty\b|\bexchange\b"),
    ("deal_mna", r"\bacqui|\bmerger\b|\bjoint venture\b|\bstake\b|\binvestment\b|\bdeal\b|\bbuyout\b"),
    ("orders", r"\border\b|\bcontract\b|\btender\b|\bproject\b|\bMoU\b"),
    ("capital", r"\bdividend\b|\bbuyback\b|\bbonus\b|\bstock split\b|\bQIP\b|\bIPO\b|\brights issue\b"),
    ("analyst", r"\bbuy\b|\bsell\b|\bhold\b|\btarget price\b|\bupgrade|\bdowngrade|\bbrokerage\b"),
    ("leadership", r"\bCEO\b|\bMD\b|\bCFO\b|\bchairman\b|\bresign|\bappoint"),
    ("risk", r"\bfraud\b|\bprobe\b|\bdefault\b|\bED\b|\btax notice\b|\bslump\b|\bcrash\b"),
]

_CACHE = {}
_CACHE_LOCK = threading.Lock()
_DB_LOCK = threading.Lock()


def _resolve_db_path():
    env_db = os.environ.get("DB_PATH", "").strip()
    if env_db:
        return Path(env_db)
    data_dir = os.environ.get("DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir) / "analyser.db"
    vol = Path("/data")
    if vol.is_dir() and os.access(str(vol), os.W_OK):
        return vol / "analyser.db"
    if os.environ.get("VERCEL"):
        return Path("/tmp") / "analyser.db"
    return TRADER / "analyser.db"


def _db_connect():
    db_path = _resolve_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS watchlist (
            id TEXT PRIMARY KEY,
            symbol TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            buy_limit REAL,
            sell_target REAL,
            stop_loss REAL,
            qty INTEGER,
            notes TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS stock_notes (
            id TEXT PRIMARY KEY,
            symbol TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Point',
            title TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL,
            target_price REAL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_notes_symbol ON stock_notes(symbol)")
    conn.commit()
    return conn


def _opt_float(val):
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return None if math.isnan(num) or math.isinf(num) else num
    except (TypeError, ValueError):
        return None


def _opt_int(val):
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _row_to_watch(row):
    return {
        "id": row["id"],
        "symbol": row["symbol"],
        "name": row["name"],
        "buyLimit": row["buy_limit"] if row["buy_limit"] is not None else "",
        "sellTarget": row["sell_target"] if row["sell_target"] is not None else "",
        "stopLoss": row["stop_loss"] if row["stop_loss"] is not None else "",
        "qty": row["qty"] if row["qty"] is not None else "",
        "notes": row["notes"] or "",
        "updatedAt": row["updated_at"],
    }


def _row_to_note(row):
    return {
        "id": row["id"],
        "symbol": row["symbol"],
        "category": row["category"],
        "title": row["title"],
        "body": row["body"],
        "targetPrice": row["target_price"] if row["target_price"] is not None else "",
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def db_list_watchlist():
    with _DB_LOCK:
        conn = _db_connect()
        try:
            rows = conn.execute("SELECT * FROM watchlist ORDER BY updated_at DESC").fetchall()
            return [_row_to_watch(r) for r in rows]
        finally:
            conn.close()


def db_upsert_watchlist(payload):
    items_in = payload.get("items") if isinstance(payload, dict) and isinstance(payload.get("items"), list) else [payload]
    now_iso = _ist_now().strftime("%Y-%m-%d %H:%M:%S IST")
    saved_last = None

    with _DB_LOCK:
        conn = _db_connect()
        try:
            for item in items_in:
                if not isinstance(item, dict):
                    continue
                raw_sym = str(item.get("symbol") or "").strip()
                if not raw_sym:
                    continue
                symbol = resolve_indian_symbol(raw_sym)
                name = str(item.get("name") or symbol).strip() or symbol
                buy_limit = _opt_float(item.get("buyLimit", item.get("buy_limit")))
                sell_target = _opt_float(item.get("sellTarget", item.get("sell_target")))
                stop_loss = _opt_float(item.get("stopLoss", item.get("stop_loss")))
                qty = _opt_int(item.get("qty"))
                notes = str(item.get("notes") or "").strip()
                req_id = str(item.get("id") or "").strip()

                existing = None
                if req_id:
                    existing = conn.execute("SELECT * FROM watchlist WHERE id = ?", (req_id,)).fetchone()
                if existing is None:
                    existing = conn.execute("SELECT * FROM watchlist WHERE symbol = ?", (symbol,)).fetchone()

                if existing is not None:
                    item_id = existing["id"]
                    conn.execute(
                        """
                        UPDATE watchlist
                        SET symbol = ?, name = ?, buy_limit = ?, sell_target = ?, stop_loss = ?, qty = ?, notes = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (symbol, name, buy_limit, sell_target, stop_loss, qty, notes, now_iso, item_id),
                    )
                else:
                    item_id = req_id or uuid.uuid4().hex[:12]
                    conn.execute(
                        """
                        INSERT INTO watchlist (id, symbol, name, buy_limit, sell_target, stop_loss, qty, notes, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (item_id, symbol, name, buy_limit, sell_target, stop_loss, qty, notes, now_iso),
                    )
                row = conn.execute("SELECT * FROM watchlist WHERE id = ?", (item_id,)).fetchone()
                if row:
                    saved_last = _row_to_watch(row)
            conn.commit()
            rows = conn.execute("SELECT * FROM watchlist ORDER BY updated_at DESC").fetchall()
            return saved_last, [_row_to_watch(r) for r in rows]
        finally:
            conn.close()


def db_delete_watchlist(item_id):
    target = str(item_id or "").strip()
    with _DB_LOCK:
        conn = _db_connect()
        try:
            conn.execute("DELETE FROM watchlist WHERE id = ? OR symbol = ?", (target, target.upper()))
            conn.commit()
            rows = conn.execute("SELECT * FROM watchlist ORDER BY updated_at DESC").fetchall()
            return [_row_to_watch(r) for r in rows]
        finally:
            conn.close()


def db_list_notes(symbol=""):
    sym = str(symbol or "").strip().upper()
    with _DB_LOCK:
        conn = _db_connect()
        try:
            if sym:
                rows = conn.execute("SELECT * FROM stock_notes WHERE symbol = ? ORDER BY updated_at DESC", (sym,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM stock_notes ORDER BY updated_at DESC").fetchall()
            return [_row_to_note(r) for r in rows]
        finally:
            conn.close()


def db_upsert_note(payload):
    if not isinstance(payload, dict):
        raise MarketError("Invalid note payload")
    raw_sym = str(payload.get("symbol") or "").strip()
    body = str(payload.get("body") or payload.get("point") or "").strip()
    if not raw_sym:
        raise MarketError("Symbol is required")
    if not body:
        raise MarketError("Note/point text cannot be empty")
    symbol = resolve_indian_symbol(raw_sym)
    category = str(payload.get("category") or "Point").strip()[:40] or "Point"
    title = str(payload.get("title") or "").strip()[:120]
    target_price = _opt_float(payload.get("targetPrice", payload.get("target_price")))
    now_iso = _ist_now().strftime("%Y-%m-%d %H:%M:%S IST")
    req_id = str(payload.get("id") or "").strip()

    with _DB_LOCK:
        conn = _db_connect()
        try:
            existing = conn.execute("SELECT * FROM stock_notes WHERE id = ?", (req_id,)).fetchone() if req_id else None
            if existing is not None:
                note_id = existing["id"]
                conn.execute(
                    """
                    UPDATE stock_notes
                    SET symbol = ?, category = ?, title = ?, body = ?, target_price = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (symbol, category, title, body, target_price, now_iso, note_id),
                )
            else:
                note_id = req_id or uuid.uuid4().hex[:12]
                conn.execute(
                    """
                    INSERT INTO stock_notes (id, symbol, category, title, body, target_price, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (note_id, symbol, category, title, body, target_price, now_iso, now_iso),
                )
            conn.commit()
            saved = _row_to_note(conn.execute("SELECT * FROM stock_notes WHERE id = ?", (note_id,)).fetchone())
            rows = conn.execute("SELECT * FROM stock_notes WHERE symbol = ? ORDER BY updated_at DESC", (symbol,)).fetchall()
            return saved, [_row_to_note(r) for r in rows]
        finally:
            conn.close()


def db_delete_note(note_id, symbol=""):
    target = str(note_id or "").strip()
    sym = str(symbol or "").strip().upper()
    with _DB_LOCK:
        conn = _db_connect()
        try:
            conn.execute("DELETE FROM stock_notes WHERE id = ?", (target,))
            conn.commit()
            if sym:
                rows = conn.execute("SELECT * FROM stock_notes WHERE symbol = ? ORDER BY updated_at DESC", (sym,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM stock_notes ORDER BY updated_at DESC").fetchall()
            return [_row_to_note(r) for r in rows]
        finally:
            conn.close()


def db_stats():
    db_path = _resolve_db_path()
    with _DB_LOCK:
        conn = _db_connect()
        try:
            w_cnt = conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]
            n_cnt = conn.execute("SELECT COUNT(*) FROM stock_notes").fetchone()[0]
            return {
                "engine": "sqlite3",
                "db_path": str(db_path),
                "persistent_volume": str(db_path).startswith("/data") or bool(os.environ.get("DATA_DIR")),
                "watchlist_count": int(w_cnt),
                "notes_count": int(n_cnt),
            }
        finally:
            conn.close()


class MarketError(Exception):
    pass


def _cache_get(key, ttl):
    now = time.time()
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if item and now - item[0] < ttl:
            return item[1]
    return None


def _cache_set(key, value):
    with _CACHE_LOCK:
        if len(_CACHE) > 256:
            oldest = sorted(_CACHE.items(), key=lambda kv: kv[1][0])[:64]
            for k, _ in oldest:
                _CACHE.pop(k, None)
        _CACHE[key] = (time.time(), value)


def _http_get(url, timeout=15, accept="application/json"):
    req = Request(url, headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw
    except HTTPError as exc:
        raise MarketError(f"HTTP {exc.code} from upstream")
    except URLError as exc:
        raise MarketError(f"Network error: {exc.reason}")
    except OSError as exc:
        raise MarketError(f"Request error: {exc}")


def _ist_now():
    return datetime.datetime.now(tz=IST)


def ist_market_status(now_ist=None):
    now_ist = now_ist or _ist_now()
    wd = now_ist.weekday()
    mins = now_ist.hour * 60 + now_ist.minute
    open_m = 9 * 60 + 15
    close_m = 15 * 60 + 30
    is_weekday = wd < 5
    holiday = NSE_HOLIDAYS.get(now_ist.date().isoformat()) if is_weekday else None
    is_open = is_weekday and not holiday and (open_m <= mins < close_m)
    if not is_weekday:
        reason = "Weekend (NSE/BSE closed)"
    elif holiday:
        reason = f"NSE holiday: {holiday}"
    elif mins < open_m:
        reason = "Pre-open / before 09:15 IST"
    elif mins >= close_m:
        reason = "After 15:30 IST close"
    else:
        reason = "Regular NSE/BSE session"
    return {
        "open": is_open,
        "now_ist": now_ist.strftime("%Y-%m-%d %H:%M IST"),
        "hours": "09:15 - 15:30 IST",
        "reason": reason,
        "holiday": holiday,
        "calendar_known": now_ist.year in (2026, 2027),
    }


def _yahoo_json(path_and_query, ttl=60):
    cache_key = f"yahoo:{path_and_query}"
    cached = _cache_get(cache_key, ttl)
    if cached is not None:
        return cached
    last_err = None
    for idx, host in enumerate(HOSTS):
        if idx:
            time.sleep(0.25)
        url = f"https://{host}.finance.yahoo.com{path_and_query}"
        try:
            data = json.loads(_http_get(url).decode("utf-8", "replace"))
            _cache_set(cache_key, data)
            return data
        except (MarketError, ValueError) as exc:
            last_err = exc
    raise MarketError(str(last_err or "Yahoo Finance unavailable"))


def _exchange_label(exch, symbol):
    sym = str(symbol or "").upper()
    ex = str(exch or "").upper()
    if sym.endswith(".NS") or ex in ("NSI", "NSE"):
        return "NSE"
    if sym.endswith(".BO") or ex == "BSE":
        return "BSE"
    return ex or "INDIA"


def _is_indian_quote(q):
    sym = str(q.get("symbol") or "").upper()
    ex = str(q.get("exchange") or "").upper()
    return sym.endswith(".NS") or sym.endswith(".BO") or sym in ("^NSEI", "^BSESN", "^NSEBANK", "^INDIAVIX") or ex in ("NSI", "NSE", "BSE")


def search_indian_stocks(query):
    q = (query or "").strip()
    if not q:
        return {"query": "", "source": "directory", "results": POPULAR_INDIA_STOCKS[:15]}

    q_low = q.lower()
    local_hits = []
    seen_local = set()
    for item in POPULAR_INDIA_STOCKS:
        sym_base = item["symbol"].split(".")[0].lower()
        if q_low in item["symbol"].lower() or q_low in sym_base or q_low in item["name"].lower() or q_low in item["sector"].lower():
            local_hits.append(dict(item, source="directory"))
            seen_local.add(item["symbol"])
    for cap_key, cap_title, _sub, entries in CAP_BUCKETS:
        for sym, cname in entries:
            if sym in seen_local:
                continue
            sym_base = sym.split(".")[0].lower()
            if q_low in sym.lower() or q_low in sym_base or q_low in cname.lower() or q_low in cap_title.lower():
                local_hits.append({"symbol": sym, "name": cname, "exchange": "NSE", "sector": cap_title, "source": "directory"})
                seen_local.add(sym)

    live_hits = []
    note = None
    try:
        queries = [q]
        q_clean = re.sub(r"(?:\b|\s*)(?:limited|ltd\.?)\s*$", "", q, flags=re.I).strip()
        if q_clean and q_clean.lower() != q_low and len(q_clean) >= 2:
            queries.append(q_clean)
        for qry in queries:
            data = _yahoo_json(
                f"/v1/finance/search?q={quote(qry)}&quotesCount=15&newsCount=0&region=IN&lang=en-IN",
                ttl=300,
            )
            for item in data.get("quotes") or []:
                if not _is_indian_quote(item):
                    continue
                sym = str(item.get("symbol") or "").upper()
                name = item.get("longname") or item.get("shortname") or sym
                live_hits.append({
                    "symbol": sym,
                    "name": name,
                    "exchange": _exchange_label(item.get("exchange"), sym),
                    "quote_type": item.get("quoteType") or "EQUITY",
                    "sector": item.get("sectorDisp") or item.get("industryDisp") or "",
                    "source": "yahoo",
                })
            if live_hits:
                break
    except MarketError as exc:
        note = f"Live search fallback to local NSE/BSE directory ({exc})"

    # Merge live NSE/BSE results first, then directory hits without duplicates
    seen = set()
    merged = []
    for row in sorted(live_hits, key=lambda r: (0 if r["symbol"].endswith(".NS") else 1 if r["symbol"].endswith(".BO") else 2)):
        if row["symbol"] not in seen:
            seen.add(row["symbol"])
            merged.append(row)
    for row in local_hits:
        if row["symbol"] not in seen:
            seen.add(row["symbol"])
            merged.append(row)

    return {
        "query": q,
        "source": "yahoo+directory" if live_hits else "directory",
        "note": note,
        "results": merged[:15],
    }


def resolve_indian_symbol(raw_input):
    """Turn a stock name or ticker (e.g. 'Reliance', 'TCS', 'RELIANCE.NS') into an NSE/BSE symbol."""
    text = (raw_input or "").strip()
    if not text:
        return "RELIANCE.NS"
    upper = text.upper()
    if upper.endswith(".NS") or upper.endswith(".BO") or upper.startswith("^"):
        return upper

    # Exact ticker match in built-in directory
    for item in POPULAR_INDIA_STOCKS:
        if item["symbol"].split(".")[0].upper() == upper:
            return item["symbol"]
    for _ck, _ct, _cs, entries in CAP_BUCKETS:
        for sym, _cname in entries:
            if sym.split(".")[0].upper() == upper:
                return sym

    # Search Yahoo + directory
    res = search_indian_stocks(text)
    if res["results"]:
        return res["results"][0]["symbol"]

    # Last resort: plain uppercase ticker with .NS if alphanumeric
    clean = re.sub(r"[^A-Z0-9&-]", "", upper)
    return f"{clean}.NS" if clean else "RELIANCE.NS"


def fetch_yahoo_chart(symbol, range_str="1y", interval="1d", ttl=60):
    sym = quote(symbol.strip().upper(), safe="^")
    data = _yahoo_json(f"/v8/finance/chart/{sym}?range={range_str}&interval={interval}", ttl=ttl)
    chart = data.get("chart") if isinstance(data, dict) else None
    if not isinstance(chart, dict):
        raise MarketError(f"Unexpected Yahoo response for {symbol}")
    result = chart.get("result")
    if not result:
        err = (chart.get("error") or {}).get("description") or "No data found"
        raise MarketError(f"{symbol}: {err}")
    return result[0]


def _parse_daily_bars(chart_res):
    stamps = chart_res.get("timestamp") or []
    quote_obj = ((chart_res.get("indicators") or {}).get("quote") or [{}])[0] or {}
    opens = quote_obj.get("open") or []
    highs = quote_obj.get("high") or []
    lows = quote_obj.get("low") or []
    closes = quote_obj.get("close") or []
    vols = quote_obj.get("volume") or []

    by_day = {}
    for i, ts in enumerate(stamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = vols[i] if i < len(vols) else 0
        if ts is None or c is None or c <= 0:
            continue
        c_f = float(c)
        o_f = float(o) if (o is not None and o > 0) else c_f
        h_f = max(float(h) if (h is not None and h > 0) else c_f, o_f, c_f)
        l_f = min(float(l) if (l is not None and l > 0) else c_f, o_f, c_f)
        day_str = datetime.datetime.fromtimestamp(int(ts), tz=IST).date().isoformat()
        by_day[day_str] = {
            "date": day_str,
            "o": o_f,
            "h": h_f,
            "l": l_f,
            "c": c_f,
            "v": float(v or 0),
        }
    return [by_day[d] for d in sorted(by_day)]


def _parse_intraday_ist_bars(chart_res):
    stamps = chart_res.get("timestamp") or []
    quote_obj = ((chart_res.get("indicators") or {}).get("quote") or [{}])[0] or {}
    opens = quote_obj.get("open") or []
    highs = quote_obj.get("high") or []
    lows = quote_obj.get("low") or []
    closes = quote_obj.get("close") or []
    vols = quote_obj.get("volume") or []

    bars = {}
    open_min = 9 * 60 + 15
    session_bars = 75  # 09:15 to 15:30 IST in 5-min bars
    for i, ts in enumerate(stamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = vols[i] if i < len(vols) else 0
        if ts is None or None in (o, h, l, c) or c <= 0 or o <= 0:
            continue
        ts_int = int(ts)
        if ts_int % 300:
            continue
        dt_ist = datetime.datetime.fromtimestamp(ts_int, tz=IST)
        mins = dt_ist.hour * 60 + dt_ist.minute - open_min
        if mins < 0 or mins >= session_bars * 5:
            continue
        bars[ts_int] = {
            "date": dt_ist.date().isoformat(),
            "slot": mins // 5,
            "time": dt_ist.strftime("%H:%M"),
            "o": float(o),
            "h": float(h),
            "l": float(l),
            "c": float(c),
            "v": float(v or 0),
        }
    return [bars[t] for t in sorted(bars)]


def _sma(values, n):
    if len(values) < n:
        return None
    return round(sum(values[-n:]) / n, 2)


def _rsi(closes, period=14):
    if len(closes) <= period:
        return None
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_g = sum(gains) / period
    avg_l = sum(losses) / period
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(diff, 0.0)) / period
        avg_l = (avg_l * (period - 1) + max(-diff, 0.0)) / period
    if avg_l == 0:
        return 100.0
    rs = avg_g / avg_l
    return round(100.0 - (100.0 / (1.0 + rs)), 1)


def _atr(bars, period=14):
    if len(bars) <= period:
        return None
    trs = []
    for i in range(1, len(bars)):
        b = bars[i]
        pc = bars[i - 1]["c"]
        trs.append(max(b["h"] - b["l"], abs(b["h"] - pc), abs(b["l"] - pc)))
    if len(trs) < period:
        return None
    return round(sum(trs[-period:]) / period, 2)


def _period_return(closes, bars_back):
    if len(closes) <= bars_back or closes[-1 - bars_back] <= 0:
        return None
    return round((closes[-1] / closes[-1 - bars_back] - 1.0) * 100.0, 2)


def compute_stock_details(symbol):
    chart_res = fetch_yahoo_chart(symbol, range_str="1y", interval="1d", ttl=60)
    meta = chart_res.get("meta") or {}
    bars = _parse_daily_bars(chart_res)
    if not bars:
        raise MarketError(f"No historical OHLCV bars returned for {symbol}")

    closes = [b["c"] for b in bars]
    vols = [b["v"] for b in bars]
    last_bar = bars[-1]

    price = float(meta.get("regularMarketPrice") or last_bar["c"])
    prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or (closes[-2] if len(closes) >= 2 else price))
    change = round(price - prev_close, 2)
    change_pct = round((price / prev_close - 1.0) * 100.0, 2) if prev_close else 0.0

    day_high = float(meta.get("regularMarketDayHigh") or last_bar["h"])
    day_low = float(meta.get("regularMarketDayLow") or last_bar["l"])
    w52_high = float(meta.get("fiftyTwoWeekHigh") or max(b["h"] for b in bars))
    w52_low = float(meta.get("fiftyTwoWeekLow") or min(b["l"] for b in bars))
    vol_today = float(meta.get("regularMarketVolume") or last_bar["v"] or 0)
    avg_vol_20 = (sum(vols[-20:]) / min(20, len(vols))) if vols else 0.0

    log_rets = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0 and closes[i] > 0:
            log_rets.append(math.log(closes[i] / closes[i - 1]))
    ann_vol = round(statistics.stdev(log_rets) * math.sqrt(252) * 100.0, 2) if len(log_rets) >= 5 else None

    atr14 = _atr(bars, 14)
    atr_pct = round((atr14 / price) * 100.0, 2) if (atr14 and price > 0) else None

    rmt = meta.get("regularMarketTime")
    updated_ist = (
        datetime.datetime.fromtimestamp(int(rmt), tz=IST).strftime("%Y-%m-%d %H:%M IST")
        if isinstance(rmt, (int, float))
        else last_bar["date"]
    )

    sym_up = str(meta.get("symbol") or symbol).upper()
    name = meta.get("longName") or meta.get("shortName") or sym_up
    for row in POPULAR_INDIA_STOCKS:
        if row["symbol"] == sym_up and name == sym_up:
            name = row["name"]
            break

    w52_pos = None
    if w52_high > w52_low:
        w52_pos = round(((price - w52_low) / (w52_high - w52_low)) * 100.0, 1)

    return {
        "symbol": sym_up,
        "name": name,
        "exchange": _exchange_label(meta.get("exchangeName"), sym_up),
        "currency": meta.get("currency") or "INR",
        "instrument_type": meta.get("instrumentType") or "EQUITY",
        "updated_ist": updated_ist,
        "market": ist_market_status(),
        "price": round(price, 2),
        "prev_close": round(prev_close, 2),
        "change": change,
        "change_pct": change_pct,
        "day_high": round(day_high, 2),
        "day_low": round(day_low, 2),
        "week52_high": round(w52_high, 2),
        "week52_low": round(w52_low, 2),
        "week52_pos_pct": w52_pos,
        "volume": int(vol_today),
        "avg_volume_20d": int(round(avg_vol_20)) if avg_vol_20 else None,
        "volume_ratio": round(vol_today / avg_vol_20, 2) if avg_vol_20 > 0 else None,
        "sma20": _sma(closes, 20),
        "sma50": _sma(closes, 50),
        "sma200": _sma(closes, 200),
        "rsi14": _rsi(closes, 14),
        "atr14": atr14,
        "atr_pct": atr_pct,
        "annualized_vol_pct": ann_vol,
        "returns": {
            "1W": _period_return(closes, 5),
            "1M": _period_return(closes, 21),
            "3M": _period_return(closes, 63),
            "6M": _period_return(closes, 126),
            "1Y": _period_return(closes, min(len(closes) - 1, 250)) if len(closes) > 10 else None,
        },
        "_daily_bars": bars,
        "history": [
            {
                "date": b["date"],
                "close": round(b["c"], 2),
                "high": round(b["h"], 2),
                "low": round(b["l"], 2),
                "volume": int(b["v"]),
            }
            for b in bars[-60:]
        ],
    }


def _pct(sorted_arr, q):
    if not sorted_arr:
        return 0.0
    return sorted_arr[min(len(sorted_arr) - 1, max(0, int(q * len(sorted_arr))))]


def _next_trading_dates(start_date, n):
    out = []
    cur = start_date
    while len(out) < n:
        cur += datetime.timedelta(days=1)
        if cur.weekday() < 5 and cur.isoformat() not in NSE_HOLIDAYS:
            out.append(cur.isoformat())
    return out


def _simulate_paths(pool_fn, steps, start_price, stop_price, target_price, replays, seed):
    rng = random.Random(seed)
    outcomes = []
    closes = []
    sample_paths = []
    all_steps = [[] for _ in range(steps + 1)]

    for idx in range(replays):
        p = start_price
        outcome = None
        keep_sample = idx < 8
        path = [round(p, 2)]
        all_steps[0].append(p)
        for step_idx in range(1, steps + 1):
            _, h_r, l_r, c_r = pool_fn(rng, step_idx)
            hi = p * h_r
            lo = p * l_r
            cl = p * c_r
            if outcome is None:
                if lo <= stop_price:
                    outcome = "stop"
                elif hi >= target_price:
                    outcome = "target"
            p = cl
            all_steps[step_idx].append(p)
            if keep_sample:
                path.append(round(p, 2))
        outcomes.append(outcome or "open")
        closes.append(p)
        if keep_sample:
            sample_paths.append(path)

    bands = []
    for col in all_steps:
        col.sort()
        bands.append([round(_pct(col, q), 2) for q in (0.05, 0.25, 0.50, 0.75, 0.95)])

    srt = sorted(closes)
    lo_h, hi_h = _pct(srt, 0.01), _pct(srt, 0.99)
    n_bins = 24
    width = (hi_h - lo_h) / n_bins
    bins = [0] * n_bins
    for c in srt:
        b = int((c - lo_h) / width) if width > 0 else 0
        if 0 <= b < n_bins:
            bins[b] += 1

    p_target = outcomes.count("target") / replays
    p_stop = outcomes.count("stop") / replays
    p_neither = outcomes.count("open") / replays
    p_green = sum(1 for o, c in zip(outcomes, closes) if o == "target" or (o == "open" and c > start_price)) / replays
    p_end_above = sum(1 for c in closes if c > start_price) / replays
    p_up5 = sum(1 for c in closes if c >= start_price * 1.05) / replays
    p_up0_5 = sum(1 for c in closes if start_price <= c < start_price * 1.05) / replays
    p_dn0_5 = sum(1 for c in closes if start_price * 0.95 <= c < start_price) / replays
    p_dn5 = sum(1 for c in closes if c < start_price * 0.95) / replays

    p50 = round(_pct(srt, 0.50), 2)
    exp_ret = round(((sum(closes) / replays) / start_price - 1.0) * 100.0, 2)

    return {
        "bands": bands,
        "sample_paths": sample_paths,
        "hist": {"lo": round(lo_h, 2), "hi": round(hi_h, 2), "bins": bins},
        "probabilities": {
            "target_first": round(p_target * 100.0, 1),
            "stop_first": round(p_stop * 100.0, 1),
            "still_open": round(p_neither * 100.0, 1),
            "green_outcome": round(p_green * 100.0, 1),
            "end_above_current": round(p_end_above * 100.0, 1),
            "buckets": {
                "up_5_plus": round(p_up5 * 100.0, 1),
                "up_0_to_5": round(p_up0_5 * 100.0, 1),
                "down_0_to_5": round(p_dn0_5 * 100.0, 1),
                "down_5_plus": round(p_dn5 * 100.0, 1),
            },
        },
        "summary": {
            "p5_close": round(_pct(srt, 0.05), 2),
            "p25_close": round(_pct(srt, 0.25), 2),
            "median_close": p50,
            "p75_close": round(_pct(srt, 0.75), 2),
            "p95_close": round(_pct(srt, 0.95), 2),
            "expected_return_pct": exp_ret,
            "median_return_pct": round((p50 / start_price - 1.0) * 100.0, 2),
        },
    }


def compute_prediction(details, horizon="15d", stop_pct=None, target_pct=None, replays=5000, seed=19):
    price = details["price"]
    bars = details["_daily_bars"]
    replays = max(200, min(15000, int(replays)))
    seed = int(seed)

    if horizon == "intraday":
        try:
            res5 = fetch_yahoo_chart(details["symbol"], range_str="60d", interval="5m", ttl=120)
            bars5 = _parse_intraday_ist_bars(res5)
            days = {}
            for b in bars5:
                days.setdefault(b["date"], {})[b["slot"]] = b
            full_days = [
                [days[d][i] for i in range(75)]
                for d in sorted(days)
                if len(days[d]) == 75
            ]
            if len(full_days) < 12:
                raise MarketError(f"Only {len(full_days)} complete 75-bar NSE 5m sessions found (need 12+)")

            pool = [[] for _ in range(75)]
            for sess in full_days:
                for i in range(1, 75):
                    pc = sess[i - 1]["c"]
                    pool[i].append((sess[i]["o"] / pc, sess[i]["h"] / pc, sess[i]["l"] / pc, sess[i]["c"] / pc))

            now_ist = _ist_now()
            open_min = 9 * 60 + 15
            cur_slot = 0
            if ist_market_status(now_ist)["open"]:
                mins = now_ist.hour * 60 + now_ist.minute - open_min
                cur_slot = max(0, min(72, mins // 5))
            steps = 74 - cur_slot

            atr_pct = details.get("atr_pct") or 2.0
            s_pct = float(stop_pct) if stop_pct and stop_pct > 0 else round(max(0.6, min(4.0, atr_pct * 0.65)), 2)
            t_pct = float(target_pct) if target_pct and target_pct > 0 else round(max(1.0, min(8.0, s_pct * 1.6)), 2)
            stop_price = round(price * (1.0 - s_pct / 100.0), 2)
            target_price = round(price * (1.0 + t_pct / 100.0), 2)

            def pool_fn(rng, step_idx):
                slot = min(74, max(1, cur_slot + step_idx + rng.randint(-2, 2)))
                return rng.choice(pool[slot])

            sim = _simulate_paths(pool_fn, steps, price, stop_price, target_price, replays, seed)
            labels = []
            for j in range(cur_slot, 75):
                m_total = open_min + 5 * (j + 1)
                labels.append("%02d:%02d IST" % divmod(m_total, 60))

            return _format_prediction_output(
                details, sim, "intraday", f"Intraday session (5m bars, {len(full_days)} NSE sessions)",
                labels, price, stop_price, target_price, s_pct, t_pct, replays, seed, len(full_days)
            )
        except MarketError as exc:
            # Fall back transparently to 5-day daily forecast if intraday 5m pool isn't usable
            fallback_note = f"Intraday 5m unavailable ({exc}); switched to 5-day daily bootstrap."
            horizon = "5d"
    else:
        fallback_note = None

    horizon_map = {"5d": 5, "10d": 10, "15d": 15, "30d": 30}
    days_n = horizon_map.get(horizon, 15)
    horizon_key = f"{days_n}d"

    if len(bars) < 5:
        raise MarketError(f"Not enough daily history for {details['symbol']} ({len(bars)} days, need at least 5)")

    daily_pool = []
    for i in range(1, len(bars)):
        pc = bars[i - 1]["c"]
        if pc > 0:
            daily_pool.append((bars[i]["o"] / pc, bars[i]["h"] / pc, bars[i]["l"] / pc, bars[i]["c"] / pc))

    atr_pct = details.get("atr_pct") or 2.0
    scale = math.sqrt(days_n / 5.0)
    default_stop = round(max(2.0, min(15.0, atr_pct * 1.4 * scale)), 2)
    s_pct = float(stop_pct) if stop_pct and stop_pct > 0 else default_stop
    t_pct = float(target_pct) if target_pct and target_pct > 0 else round(min(30.0, s_pct * 1.75), 2)
    stop_price = round(price * (1.0 - s_pct / 100.0), 2)
    target_price = round(price * (1.0 + t_pct / 100.0), 2)

    def daily_pool_fn(rng, _step):
        return rng.choice(daily_pool)

    sim = _simulate_paths(daily_pool_fn, days_n, price, stop_price, target_price, replays, seed)
    last_date = datetime.date.fromisoformat(bars[-1]["date"])
    labels = [last_date.isoformat()] + _next_trading_dates(last_date, days_n)

    out = _format_prediction_output(
        details, sim, horizon_key, f"Next {days_n} trading days (from {len(daily_pool)} daily bars)",
        labels, price, stop_price, target_price, s_pct, t_pct, replays, seed, len(daily_pool)
    )
    if fallback_note:
        out["note"] = fallback_note
    elif len(bars) < 25:
        out["note"] = f"Limited history ({len(bars)} trading days): forecast cone has higher uncertainty."
    return out


def _format_prediction_output(details, sim, mode, horizon_label, labels, price, stop_price, target_price,
                              s_pct, t_pct, replays, seed, pool_size):
    probs = sim["probabilities"]
    pt = probs["target_first"]
    ps = probs["stop_first"]
    rr = round(t_pct / s_pct, 2) if s_pct > 0 else 0.0
    even_pct = round(100.0 / (1.0 + rr), 1) if rr > 0 else 50.0
    decided = pt + ps
    hit_share = (pt / decided * 100.0) if decided > 0 else 50.0
    gap = hit_share - even_pct
    if decided < 5:
        verdict = f"Mostly range-bound within stop/target ({probs['still_open']}% stayed inside)"
    elif abs(gap) < 5:
        verdict = f"Balanced / coin-flip vs {rr}:1 R:R break-even ({hit_share:.1f}% target share)"
    elif gap >= 15:
        verdict = f"Skewed toward target ({pt:.1f}% target first vs {ps:.1f}% stop first)"
    elif gap >= 5:
        verdict = f"Modestly favors target ({pt:.1f}% target first vs {ps:.1f}% stop first)"
    elif gap <= -15:
        verdict = f"Skewed toward stop ({ps:.1f}% stop first vs {pt:.1f}% target first)"
    else:
        verdict = f"Modestly favors stop ({ps:.1f}% stop first vs {pt:.1f}% target first)"

    return {
        "mode": mode,
        "horizon_label": horizon_label,
        "replays": replays,
        "seed": seed,
        "pool_size": pool_size,
        "current_price": price,
        "stop_price": stop_price,
        "target_price": target_price,
        "stop_pct": s_pct,
        "target_pct": t_pct,
        "risk_reward": rr,
        "labels": labels,
        "bands": sim["bands"],
        "sample_paths": sim["sample_paths"],
        "hist": sim["hist"],
        "probabilities": probs,
        "summary": sim["summary"],
        "verdict": verdict,
        "disclaimer": "Historical bootstrap simulation using this stock's own recent bars. Shows statistical possibilities, not investment advice.",
    }


def _clean_html(text):
    plain = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", plain).strip()


def _parse_pub_time(text):
    if not text:
        return None
    raw = text.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError):
        dt = None
    if dt is None:
        try:
            dt = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(IST)


def _tag_india_news(title, summary):
    hay = f"{title} {summary}"
    return [name for name, rx in INDIA_NEWS_TAGS if re.search(rx, hay, re.I)]


NEWS_POS_RX = re.compile(
    r"\b(?:surge[sd]?|rally|rallies|jump[sd]?|gain[sd]?|soar[sd]?|rise[sd]?|rose|beat[sd]?|"
    r"profit\s+up|growth|upgrade[sd]?|buy\s+rating|outperform|order\s+win|wins\s+order|"
    r"bags?\s+order|dividend|buyback|approval|record\s+high|strong\s+q[1-4]|bullish)\b",
    re.I,
)
NEWS_NEG_RX = re.compile(
    r"\b(?:fall[sd]?|fell|slump[sd]?|drop[sd]?|plunge[sd]?|crash(?:es|ed)?|decline[sd]?|"
    r"loss(?:es)?|miss(?:es|ed)?|downgrade[sd]?|sell\s+rating|underperform|penalty|fine|"
    r"probe|raid|fraud|default|weak\s+q[1-4]|bearish|cuts?\s+target)\b",
    re.I,
)
_SENTENCE_SPLIT_RX = re.compile(r"(?<!\bRs)(?<!\bMr)(?<!\bDr)(?<!\bLtd)(?<!\bPvt)(?<!\d)[.!?]\s+")


def _extract_article_bullets(title, summary):
    if not summary:
        return []
    title_norm = re.sub(r"\W+", " ", (title or "").lower()).strip()
    parts = _SENTENCE_SPLIT_RX.split(summary.strip())
    bullets = []
    for raw_part in parts:
        sent = raw_part.strip(" .-\t\n")
        if len(sent) < 24:
            continue
        if re.search(r"^(?:read more|click here|continue reading|subscribe|watch live)\b", sent, re.I):
            continue
        sent_norm = re.sub(r"\W+", " ", sent.lower()).strip()
        if sent_norm == title_norm or (title_norm and title_norm in sent_norm and len(sent_norm) <= len(title_norm) + 12):
            continue
        if len(sent) > 210:
            sent = sent[:207].rstrip() + "..."
        bullets.append(sent)
        if len(bullets) >= 2:
            break
    return bullets


def _build_news_summary(items, topic_label):
    if not items:
        return {
            "sentiment": {"label": "No Data", "pos": 0, "neg": 0, "neutral": 0, "top_tags": []},
            "summary_bullets": [],
        }

    pos = neg = neutral = 0
    tag_counts = {}
    scored = []
    for idx, it in enumerate(items):
        hay = f"{it['title']} {it.get('summary') or ''}"
        has_pos = bool(NEWS_POS_RX.search(hay))
        has_neg = bool(NEWS_NEG_RX.search(hay))
        if has_pos and not has_neg:
            pos += 1
        elif has_neg and not has_pos:
            neg += 1
        else:
            neutral += 1
        for tg in it.get("tags") or []:
            tag_counts[tg] = tag_counts.get(tg, 0) + 1

        # Rank items with real bullet summaries, market figures, or core tags higher for the summary column
        score = max(0, 20 - idx)
        if it.get("bullets"):
            score += 18
        if it.get("tags"):
            score += 8
        if re.search(r"(?:\u20b9|Rs\.?|%|crore|lakh|Q[1-4]|NSE|BSE|RBI|SEBI)", hay, re.I):
            score += 10
        scored.append((score, idx, it))

    if pos > neg + 1:
        sent_label = "Positive Bias"
    elif neg > pos + 1:
        sent_label = "Cautious Bias"
    elif pos > 0 or neg > 0:
        sent_label = "Mixed / Balanced"
    else:
        sent_label = "Informational / Neutral"

    top_tags = [
        {"tag": tg, "count": cnt}
        for tg, cnt in sorted(tag_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
    ]

    bullets = []
    theme_str = ", ".join(f"{t['tag']} ({t['count']})" for t in top_tags[:4])
    overview_txt = f"Scanned {len(items)} recent India headlines for {topic_label}: {pos} positive, {neg} cautious, {neutral} neutral."
    if theme_str:
        overview_txt += f" Key themes: {theme_str}."
    bullets.append({"tag": "overview", "text": overview_txt, "source": "Feed Summary", "time_ist": ""})

    scored.sort(key=lambda x: (x[0], -x[1]), reverse=True)
    for _sc, _idx, it in scored:
        if len(bullets) >= 7:
            break
        tag_name = (it.get("tags") or ["news"])[0]
        b_list = it.get("bullets") or []
        if b_list:
            text = f"{it['title']}: {b_list[0]}"
        else:
            text = it["title"]
        if len(text) > 235:
            text = text[:232].rstrip() + "..."
        bullets.append({
            "tag": tag_name,
            "text": text,
            "source": it.get("publisher") or "India News",
            "time_ist": it.get("time_ist") or "",
        })

    return {
        "sentiment": {
            "label": sent_label,
            "pos": pos,
            "neg": neg,
            "neutral": neutral,
            "top_tags": top_tags,
        },
        "summary_bullets": bullets,
    }


def _parse_rss_feed(xml_bytes, default_source="India News"):
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title:
            continue
        source_el = item.find("source")
        publisher = (source_el.text or "").strip() if source_el is not None and source_el.text else ""
        if not publisher:
            for child in item:
                if child.tag.rsplit("}", 1)[-1].lower() == "source" and child.text:
                    publisher = child.text.strip()
                    break
        publisher = publisher or default_source

        clean_title = title
        if publisher and clean_title.endswith(f" - {publisher}"):
            clean_title = clean_title[: -len(f" - {publisher}")].strip()
        pub_dt = _parse_pub_time(item.findtext("pubDate"))
        summary = _clean_html(item.findtext("description"))
        if summary == title or summary.startswith(clean_title):
            summary = ""
        tags = _tag_india_news(clean_title, summary)
        bullets = _extract_article_bullets(clean_title, summary)
        out.append({
            "title": clean_title,
            "link": link,
            "publisher": publisher,
            "time_ist": pub_dt.strftime("%d %b %Y, %H:%M IST") if pub_dt else "Recent",
            "_ts": pub_dt.timestamp() if pub_dt else 0.0,
            "summary": summary[:420],
            "bullets": bullets,
            "tags": tags,
        })
    return out


def fetch_india_news(query="", symbol="", name=""):
    cache_key = f"news:v2:{query}:{symbol}:{name}"
    cached = _cache_get(cache_key, 120)
    if cached is not None:
        return cached

    items = []
    notes = []

    if query.strip():
        g_query = f"({query.strip()}) (India OR NSE OR BSE OR stock market)"
        b_query = f"{query.strip()} India stock market NSE BSE"
    elif symbol or name:
        clean_name = re.sub(r"\b(Limited|Ltd\.?|Corporation|Corp\.?|India)\b", "", name or "", flags=re.I).strip()
        base = (symbol or "").lstrip("^").split(".")[0]
        terms = [f'"{clean_name}"' if clean_name else "", f'"{base}"' if base else ""]
        terms = [t for t in terms if t]
        g_query = f"({' OR '.join(terms)}) (NSE OR BSE OR stock OR share OR India) when:14d"
        b_query = f"{clean_name or base} {base} share price NSE BSE India news"
    else:
        g_query = '(NSE OR BSE OR "Nifty 50" OR Sensex OR SEBI OR RBI) "Indian stock market" OR stocks when:7d'
        b_query = "Indian stock market Nifty Sensex NSE BSE news today"

    feeds = [
        ("Google News India", f"https://news.google.com/rss/search?q={quote(g_query)}&hl=en-IN&gl=IN&ceid=IN:en"),
        ("Bing News India", f"https://www.bing.com/news/search?q={quote(b_query)}&format=rss&mkt=en-IN&setlang=en"),
    ]
    if symbol:
        feeds.append((
            "Yahoo Finance India",
            f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote(symbol.upper(), safe='^')}&region=IN&lang=en-IN",
        ))

    def pull_feed(label_url):
        label, url = label_url
        try:
            xml_bytes = _http_get(url, timeout=8, accept="application/rss+xml, application/xml, text/xml")
            return _parse_rss_feed(xml_bytes, label), None
        except MarketError as exc:
            return [], f"{label} RSS note: {exc}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        for parsed_list, err in pool.map(pull_feed, feeds):
            items.extend(parsed_list)
            if err:
                notes.append(err)

    by_key = {}
    for it in sorted(items, key=lambda x: (x["_ts"], len(x.get("summary") or "")), reverse=True):
        key = re.sub(r"\W+", " ", it["title"].lower()).strip()
        if not key:
            continue
        prev = by_key.get(key)
        if prev is None or len(it.get("summary") or "") > len(prev.get("summary") or ""):
            by_key[key] = it

    deduped = []
    for it in sorted(by_key.values(), key=lambda x: x["_ts"], reverse=True)[:25]:
        row = dict(it)
        row.pop("_ts", None)
        deduped.append(row)

    topic_label = query or name or symbol or "Indian Stock Market"
    digest = _build_news_summary(deduped, topic_label)

    result = {
        "region": "IN",
        "checked_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"),
        "query": topic_label,
        "sentiment": digest["sentiment"],
        "summary_bullets": digest["summary_bullets"],
        "items": deduped,
        "notes": notes,
    }
    _cache_set(cache_key, result)
    return result


def _quick_quote(symbol, label_name):
    try:
        res = fetch_yahoo_chart(symbol, range_str="5d", interval="1d", ttl=60)
        meta = res.get("meta") or {}
        bars = _parse_daily_bars(res)
        price = meta.get("regularMarketPrice") or (bars[-1]["c"] if bars else None)
        prev = meta.get("chartPreviousClose") or meta.get("previousClose") or (bars[-2]["c"] if len(bars) >= 2 else price)
        if not price:
            return {"symbol": symbol, "name": label_name, "error": "No price"}
        price = float(price)
        prev = float(prev or price)
        chg = round(price - prev, 2)
        chg_pct = round((price / prev - 1.0) * 100.0, 2) if prev else 0.0
        return {
            "symbol": symbol,
            "name": meta.get("shortName") or label_name,
            "exchange": _exchange_label(meta.get("exchangeName"), symbol),
            "currency": meta.get("currency") or "INR",
            "price": round(price, 2),
            "prev_close": round(prev, 2),
            "change": chg,
            "change_pct": chg_pct,
            "volume": int(meta.get("regularMarketVolume") or (bars[-1]["v"] if bars else 0)),
        }
    except MarketError as exc:
        return {"symbol": symbol, "name": label_name, "error": str(exc)}


def build_india_overview():
    cached = _cache_get("india:overview", 60)
    if cached is not None:
        return cached

    with ThreadPoolExecutor(max_workers=6) as pool:
        idx_futs = [pool.submit(_quick_quote, sym, name) for sym, name in INDIA_INDICES]
        stk_futs = [pool.submit(_quick_quote, sym, name) for sym, name in DEFAULT_INDIA_WATCHLIST]
        news_fut = pool.submit(fetch_india_news)

        indices = [f.result() for f in idx_futs]
        stocks = [f.result() for f in stk_futs]
        news = news_fut.result()

    payload = {
        "region": "IN",
        "market": ist_market_status(),
        "indices": indices,
        "watchlist": stocks,
        "news": news,
        "popular": POPULAR_INDIA_STOCKS[:18],
    }
    _cache_set("india:overview", payload)
    return payload


def _score_indian_candidate(symbol):
    details = compute_stock_details(symbol)
    bars = details["_daily_bars"]
    if len(bars) < 30:
        raise MarketError(f"{symbol}: insufficient bars")

    price = details["price"]
    sma20 = details.get("sma20")
    sma50 = details.get("sma50")
    sma200 = details.get("sma200")
    rsi = details.get("rsi14")
    vol_ratio = details.get("volume_ratio")
    ret_1m = (details.get("returns") or {}).get("1M")
    chg_pct = details.get("change_pct") or 0.0

    # Run a fast 15-day bootstrap simulation to measure statistical target vs stop odds
    pred = compute_prediction(details, horizon="15d", replays=1000, seed=19)
    probs = pred["probabilities"]
    summary = pred["summary"]

    score = 40.0
    tags = []
    reasons = []

    if sma20 and sma50 and price > sma20 > sma50:
        score += 14
        tags.append("Uptrend")
        reasons.append("Price above rising 20 & 50 DMA")
    elif sma20 and price > sma20:
        score += 7
        tags.append("Above 20 DMA")
        reasons.append("Trading above 20-day moving average")

    if sma200 and price > sma200:
        score += 8
        reasons.append("Above 200-day long-term average")

    prior_20 = [b["c"] for b in bars[-21:-1]]
    if prior_20 and bars[-1]["c"] >= max(prior_20):
        score += 12
        tags.append("20D Breakout")
        reasons.append("Closed at/above 20-day high")

    if vol_ratio and vol_ratio >= 1.25:
        score += 8
        tags.append("High Volume")
        reasons.append(f"Volume {vol_ratio}x above 20D avg")

    if rsi is not None:
        if 48 <= rsi <= 68:
            score += 9
            tags.append("Healthy Momentum")
            reasons.append(f"RSI(14) at {rsi} (bullish, not overbought)")
        elif rsi <= 36 and chg_pct > 0:
            score += 13
            tags.append("Oversold Bounce")
            reasons.append(f"Oversold RSI {rsi} turning up ({chg_pct:+.2f}%)")
        elif sma200 and price > sma200 and 36 < rsi < 48:
            score += 7
            tags.append("Pullback Support")
            reasons.append(f"Pullback RSI {rsi} above 200 DMA")
        elif rsi > 75:
            score -= 8
            tags.append("Overbought")
            reasons.append(f"Extended RSI {rsi} (>75)")

    if ret_1m is not None and ret_1m > 0:
        score += min(6.0, ret_1m * 0.4)

    edge = (probs["target_first"] - probs["stop_first"])
    above_edge = (probs["end_above_current"] - 50.0)
    score += max(-12.0, min(16.0, edge * 0.55 + above_edge * 0.35))
    score = int(round(max(10.0, min(99.0, score))))

    if not tags:
        tags.append("Watch")
    if not reasons:
        reasons.append("Ranked by 15D historical return bootstrap")

    return {
        "symbol": details["symbol"],
        "name": details["name"],
        "price": price,
        "change_pct": chg_pct,
        "rsi14": rsi,
        "volume_ratio": vol_ratio,
        "atr_pct": details.get("atr_pct"),
        "ret_1m": ret_1m,
        "score": score,
        "tags": tags,
        "reasons": reasons[:3],
        "suggested_stop": pred["stop_price"],
        "suggested_target": pred["target_price"],
        "stop_pct": pred["stop_pct"],
        "target_pct": pred["target_pct"],
        "risk_reward": pred["risk_reward"],
        "target_first_pct": probs["target_first"],
        "stop_first_pct": probs["stop_first"],
        "end_above_pct": probs["end_above_current"],
        "median_return_pct": summary["median_return_pct"],
        "median_close": summary["median_close"],
    }


def build_india_suggestions(force=False):
    if not force:
        cached = _cache_get("india:suggestions", 180)
        if cached is not None:
            return cached

    results = []
    failed = []

    def scan_one(sym):
        try:
            return _score_indian_candidate(sym), None
        except MarketError as exc:
            return None, {"symbol": sym, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=6) as pool:
        for row, err in pool.map(scan_one, SUGGESTION_UNIVERSE):
            if row:
                results.append(row)
            elif err:
                failed.append(err)

    results.sort(key=lambda r: (r["score"], r["target_first_pct"] - r["stop_first_pct"], r["end_above_pct"]), reverse=True)
    payload = {
        "region": "IN",
        "generated_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"),
        "scanned": len(results),
        "failed": len(failed),
        "horizon": "15d",
        "suggestions": results,
        "errors": failed[:5],
        "disclaimer": "Quantitative technical & historical bootstrap screener for research only. Profits are never guaranteed and this is not financial advice.",
    }
    _cache_set("india:suggestions", payload)
    return payload


def _cap_stock_snapshot(symbol, fallback_name, cap_key):
    res = fetch_yahoo_chart(symbol, range_str="1mo", interval="1d", ttl=120)
    meta = res.get("meta") or {}
    bars = _parse_daily_bars(res)
    if not bars:
        raise MarketError(f"{symbol}: no bars")

    last = bars[-1]
    price = float(meta.get("regularMarketPrice") or last["c"])
    prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or (bars[-2]["c"] if len(bars) >= 2 else price))
    day_high = float(meta.get("regularMarketDayHigh") or last["h"])
    day_low = float(meta.get("regularMarketDayLow") or last["l"])
    vol = float(meta.get("regularMarketVolume") or last["v"] or 0)
    vols = [b["v"] for b in bars[-20:] if b["v"] > 0]
    avg_vol = (sum(vols) / len(vols)) if vols else 0.0
    vol_ratio = round(vol / avg_vol, 2) if avg_vol > 0 else None

    chg_1d = round(price - prev, 2)
    pct_1d = round((price / prev - 1.0) * 100.0, 2) if prev > 0 else 0.0
    pct_5d = round((price / bars[-6]["c"] - 1.0) * 100.0, 2) if len(bars) >= 6 and bars[-6]["c"] > 0 else None
    turnover_cr = round((price * vol) / 1e7, 2) if vol > 0 else 0.0
    close_pos = ((price - day_low) / (day_high - day_low)) if day_high > day_low else 0.5
    close_pos = max(0.0, min(1.0, close_pos))

    name = meta.get("shortName") or meta.get("longName") or fallback_name
    return {
        "symbol": str(meta.get("symbol") or symbol).upper(),
        "name": name,
        "cap": cap_key,
        "price": round(price, 2),
        "change": chg_1d,
        "change_pct": pct_1d,
        "change_5d_pct": pct_5d,
        "volume": int(vol),
        "avg_volume_20d": int(round(avg_vol)) if avg_vol else None,
        "volume_ratio": vol_ratio,
        "turnover_cr": turnover_cr,
        "close_pos": round(close_pos, 2),
    }


def build_india_movers(timeframe="1d", force=False):
    tf = "5d" if timeframe == "5d" else "1d"
    cache_key = f"india:movers:{tf}"
    if not force:
        cached = _cache_get(cache_key, 180)
        if cached is not None:
            return cached

    tasks = []
    for cap_key, _title, _sub, entries in CAP_BUCKETS:
        for sym, name in entries:
            tasks.append((cap_key, sym, name))

    rows_by_cap = {cap_key: [] for cap_key, _, _, _ in CAP_BUCKETS}
    failed = []

    def fetch_one(item):
        cap_key, sym, name = item
        try:
            return cap_key, _cap_stock_snapshot(sym, name, cap_key), None
        except MarketError as exc:
            return cap_key, None, {"symbol": sym, "cap": cap_key, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        for cap_key, snap, err in pool.map(fetch_one, tasks):
            if snap:
                rows_by_cap[cap_key].append(snap)
            elif err:
                failed.append(err)

    buckets = []
    all_snapshots = []
    for cap_key, title, subtitle, _entries in CAP_BUCKETS:
        items = rows_by_cap[cap_key]
        all_snapshots.extend(items)

        def metric_pct(it):
            return it["change_5d_pct"] if (tf == "5d" and it["change_5d_pct"] is not None) else it["change_pct"]

        bought = []
        sold = []
        for it in items:
            pct = metric_pct(it)
            vr = min(4.0, max(0.7, it["volume_ratio"] or 1.0))
            enriched = dict(it, active_pct=pct)
            if pct > 0:
                enriched["flow_score"] = round(pct * vr * (0.65 + 0.35 * it["close_pos"]), 2)
                bought.append(enriched)
            elif pct < 0:
                enriched["flow_score"] = round(abs(pct) * vr * (1.0 - 0.35 * it["close_pos"]), 2)
                sold.append(enriched)

        bought.sort(key=lambda r: (r["flow_score"], r["volume"]), reverse=True)
        sold.sort(key=lambda r: (r["flow_score"], r["volume"]), reverse=True)
        buckets.append({
            "key": cap_key,
            "title": title,
            "subtitle": subtitle,
            "total": len(items),
            "advancers": len(bought),
            "decliners": len(sold),
            "most_bought": bought,
            "most_sold": sold,
        })

    top_bought_overall = sorted(
        [dict(r, active_pct=(r["change_5d_pct"] if tf == "5d" and r["change_5d_pct"] is not None else r["change_pct"]))
         for r in all_snapshots if (r["change_5d_pct"] if tf == "5d" and r["change_5d_pct"] is not None else r["change_pct"]) > 0],
        key=lambda r: (r["active_pct"] * min(4.0, max(0.7, r["volume_ratio"] or 1.0))),
        reverse=True,
    )
    top_sold_overall = sorted(
        [dict(r, active_pct=(r["change_5d_pct"] if tf == "5d" and r["change_5d_pct"] is not None else r["change_pct"]))
         for r in all_snapshots if (r["change_5d_pct"] if tf == "5d" and r["change_5d_pct"] is not None else r["change_pct"]) < 0],
        key=lambda r: (abs(r["active_pct"]) * min(4.0, max(0.7, r["volume_ratio"] or 1.0))),
        reverse=True,
    )

    payload = {
        "region": "IN",
        "timeframe": tf,
        "generated_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"),
        "scanned": len(all_snapshots),
        "failed": len(failed),
        "advancers": len(top_bought_overall),
        "decliners": len(top_sold_overall),
        "top_bought_overall": top_bought_overall[0] if top_bought_overall else None,
        "top_sold_overall": top_sold_overall[0] if top_sold_overall else None,
        "buckets": buckets,
        "errors": failed[:6],
        "note": "Buying/selling lists rank high-volume gainers (Most Bought proxy) vs high-volume decliners (Most Sold proxy) using NSE price move, volume ratio vs 20D average, and candle close strength.",
    }
    _cache_set(cache_key, payload)
    return payload


# ---------------------------------------------------------------- legacy pipeline JSON support

def sanitize(key, data):
    if not isinstance(data, dict):
        return data
    if key == "config":
        safe = dict(data)
        ua = str(safe.pop("sec_user_agent", "") or "").strip()
        safe["sec_user_agent_configured"] = bool(ua and "you@example.com" not in ua.lower())
        return safe
    if key == "timemachine" and isinstance(data.get("mc"), dict):
        safe = dict(data)
        mc = dict(data["mc"])
        mc.pop("sample_paths", None)
        safe["mc"] = mc
        return safe
    return data


def read_artifact(key):
    path = ARTIFACTS[key]
    if not path.is_file():
        return None, None, {"exists": False, "path": str(path.relative_to(ROOT)).replace("\\", "/"), "mtime": None}
    stat = path.stat()
    meta = {
        "exists": True,
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "mtime": datetime.datetime.fromtimestamp(stat.st_mtime, tz=datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    }
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return sanitize(key, raw), None, meta
    except (json.JSONDecodeError, OSError) as exc:
        meta["error"] = str(exc)
        return None, str(exc), meta


def build_dashboard():
    payload = {}
    files = {}
    errors = {}
    for key in ARTIFACTS:
        data, err, meta = read_artifact(key)
        payload[key] = data
        files[key] = meta
        if err:
            errors[key] = err
    payload["_files"] = files
    payload["_errors"] = errors
    payload["_generated_at"] = (
        datetime.datetime.now(tz=datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    return payload


def _first_param(params, name, default=""):
    vals = params.get(name)
    return vals[0] if vals else default


def _float_param(params, name):
    raw = _first_param(params, name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _int_param(params, name, default):
    raw = _first_param(params, name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _probe_endpoint(name, fn):
    t0 = time.time()
    try:
        detail = fn()
        return {"name": name, "ok": True, "latency_ms": int((time.time() - t0) * 1000), "detail": detail}
    except Exception as exc:
        return {"name": name, "ok": False, "latency_ms": int((time.time() - t0) * 1000), "detail": str(exc)}


def build_system_status(probe=False):
    with _CACHE_LOCK:
        cache_count = len(_CACHE)

    uptime_sec = max(0, int(time.time() - SERVER_STARTED_TS))
    probes = []
    if probe:
        def check_chart():
            res = fetch_yahoo_chart("^NSEI", range_str="5d", interval="1d", ttl=0)
            p = (res.get("meta") or {}).get("regularMarketPrice")
            return f"NIFTY 50 price {p}" if p else "Chart JSON OK"

        def check_search():
            raw = _http_get("https://query2.finance.yahoo.com/v1/finance/search?q=RELIANCE&quotesCount=3&newsCount=0&region=IN&lang=en-IN", timeout=8)
            data = json.loads(raw.decode("utf-8", "replace"))
            return f"{len(data.get('quotes') or [])} matches"

        def check_news():
            raw = _http_get("https://news.google.com/rss/search?q=NSE+India&hl=en-IN&gl=IN&ceid=IN:en", timeout=8, accept="application/rss+xml, application/xml")
            items = _parse_rss_feed(raw, "Google News India")
            return f"{len(items)} stories"

        with ThreadPoolExecutor(max_workers=3) as pool:
            probes = list(pool.map(lambda args: _probe_endpoint(*args), [
                ("Yahoo Finance Chart API", check_chart),
                ("Yahoo Finance India Search", check_search),
                ("Google News India RSS", check_news),
            ]))

    env_label = (
        "Vercel"
        if os.environ.get("VERCEL")
        else ("Railway" if os.environ.get("RAILWAY_ENVIRONMENT") else ("Render" if os.environ.get("RENDER") else "Local"))
    )
    try:
        storage_info = db_stats()
    except Exception as exc:
        storage_info = {"engine": "sqlite3", "error": str(exc)}

    return {
        "status": "ok",
        "environment": env_label,
        "python_version": platform.python_version(),
        "started_ist": SERVER_STARTED_IST,
        "now_ist": _ist_now().strftime("%Y-%m-%d %H:%M:%S IST"),
        "uptime_seconds": uptime_sec,
        "cache_entries": cache_count,
        "storage": storage_info,
        "market": ist_market_status(),
        "probes": probes,
    }


def fetch_batch_quotes(symbols_raw):
    raw_list = [s.strip() for s in str(symbols_raw or "").split(",") if s.strip()]
    resolved = []
    seen = set()
    for item in raw_list[:35]:
        sym = resolve_indian_symbol(item)
        if sym not in seen:
            seen.add(sym)
            resolved.append(sym)
    if not resolved:
        return {"checked_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"), "quotes": {}}

    quotes = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda s: _quick_quote(s, s), resolved))
    for q in results:
        quotes[q["symbol"]] = q
    return {
        "checked_ist": _ist_now().strftime("%Y-%m-%d %H:%M IST"),
        "quotes": quotes,
    }


def compute_stock_details_with_fallback(raw_sym):
    primary = resolve_indian_symbol(raw_sym)
    candidates = [primary]
    if primary.endswith(".NS"):
        candidates.append(primary[:-3] + ".BO")
    elif primary.endswith(".BO"):
        candidates.append(primary[:-3] + ".NS")

    base = re.sub(r"\.(NS|BO)$", "", primary, flags=re.I)
    trimmed = re.sub(r"(LIMITED|LTD)$", "", base, flags=re.I).strip()
    search_terms = [base]
    if trimmed and trimmed != base:
        search_terms.append(trimmed)

    last_err = None
    tried = set()
    for cand in candidates:
        if cand in tried:
            continue
        tried.add(cand)
        try:
            return compute_stock_details(cand)
        except MarketError as exc:
            last_err = exc

    for term in search_terms:
        try:
            hits = search_indian_stocks(term).get("results") or []
        except Exception:
            hits = []
        for h in hits[:5]:
            cand = str(h.get("symbol") or "").upper()
            if not cand or cand in tried:
                continue
            tried.add(cand)
            try:
                return compute_stock_details(cand)
            except MarketError as exc:
                last_err = exc

    raise MarketError(str(last_err or f"No NSE/BSE data found for {raw_sym}"))


def dispatch_request(method, full_path, body_bytes=b""):
    """Unified request router shared by ThreadingHTTPServer and WSGI (gunicorn)."""
    method_up = (method or "GET").upper()
    is_head = method_up == "HEAD"

    def json_res(status, value):
        body = json.dumps(value).encode("utf-8")
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ]
        return status, headers, (b"" if is_head else body)

    def bytes_res(status, content_type, body):
        headers = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ]
        return status, headers, (b"" if is_head else body)

    def parse_json_body():
        if not body_bytes:
            return {}
        try:
            return json.loads(body_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise MarketError("Invalid JSON request body")

    if method_up == "OPTIONS":
        return 204, [], b""

    if method_up not in ("GET", "HEAD", "POST", "DELETE"):
        return json_res(405, {"error": "Method not allowed"})

    parsed = urlparse(full_path or "/")
    route = parsed.path.rstrip("/") or "/"
    params = parse_qs(parsed.query)

    if route == "/api/india/watchlist":
        try:
            if method_up in ("GET", "HEAD"):
                return json_res(200, {"items": db_list_watchlist(), "storage": db_stats()})
            if method_up == "POST":
                payload = parse_json_body()
                saved, items = db_upsert_watchlist(payload)
                return json_res(200, {"item": saved, "items": items, "storage": db_stats()})
            if method_up == "DELETE":
                item_id = _first_param(params, "id", "") or _first_param(params, "symbol", "")
                if not item_id:
                    return json_res(400, {"error": "Missing id or symbol"})
                items = db_delete_watchlist(item_id)
                return json_res(200, {"ok": True, "items": items, "storage": db_stats()})
        except (MarketError, sqlite3.Error) as exc:
            return json_res(400, {"error": str(exc)})

    if route == "/api/india/stock-notes":
        try:
            sym = _first_param(params, "symbol", "")
            if method_up in ("GET", "HEAD"):
                return json_res(200, {"notes": db_list_notes(sym), "storage": db_stats()})
            if method_up == "POST":
                payload = parse_json_body()
                saved, notes = db_upsert_note(payload)
                return json_res(200, {"note": saved, "notes": notes, "storage": db_stats()})
            if method_up == "DELETE":
                note_id = _first_param(params, "id", "")
                if not note_id:
                    return json_res(400, {"error": "Missing note id"})
                notes = db_delete_note(note_id, sym)
                return json_res(200, {"ok": True, "notes": notes, "storage": db_stats()})
        except (MarketError, sqlite3.Error) as exc:
            return json_res(400, {"error": str(exc)})

    if method_up not in ("GET", "HEAD"):
        return json_res(405, {"error": "Method not allowed for this route"})

    if route == "/healthz":
        return json_res(200, {"status": "ok"})

    if route == "/favicon.ico":
        return 204, [], b""

    if route == "/api/india/overview":
        try:
            return json_res(200, build_india_overview())
        except MarketError as exc:
            return json_res(502, {"error": str(exc)})

    if route == "/api/india/suggestions":
        force = _first_param(params, "refresh", "") == "1"
        try:
            return json_res(200, build_india_suggestions(force=force))
        except MarketError as exc:
            return json_res(502, {"error": str(exc)})

    if route == "/api/india/movers":
        tf = _first_param(params, "tf", "1d")
        force = _first_param(params, "refresh", "") == "1"
        try:
            return json_res(200, build_india_movers(timeframe=tf, force=force))
        except MarketError as exc:
            return json_res(502, {"error": str(exc)})

    if route == "/api/india/status":
        probe = _first_param(params, "probe", "") == "1"
        return json_res(200, build_system_status(probe=probe))

    if route == "/api/india/quotes":
        symbols_raw = _first_param(params, "symbols", "")
        return json_res(200, fetch_batch_quotes(symbols_raw))

    if route == "/api/india/search":
        q = _first_param(params, "q", "")
        return json_res(200, search_indian_stocks(q))

    if route == "/api/india/news":
        q = _first_param(params, "q", "")
        sym = _first_param(params, "symbol", "")
        name = _first_param(params, "name", "")
        return json_res(200, fetch_india_news(query=q, symbol=sym, name=name))

    if route == "/api/india/stock":
        raw_sym = _first_param(params, "symbol", "") or _first_param(params, "q", "") or "RELIANCE.NS"
        horizon = _first_param(params, "horizon", "15d")
        stop_pct = _float_param(params, "stop_pct")
        target_pct = _float_param(params, "target_pct")
        replays = _int_param(params, "replays", 5000)
        seed = _int_param(params, "seed", 19)
        try:
            details = compute_stock_details_with_fallback(raw_sym)
            prediction = None
            prediction_note = None
            try:
                prediction = compute_prediction(
                    details, horizon=horizon, stop_pct=stop_pct, target_pct=target_pct, replays=replays, seed=seed
                )
            except MarketError as pred_exc:
                prediction_note = str(pred_exc)
            news = fetch_india_news(symbol=details["symbol"], name=details["name"])
            clean_details = {k: v for k, v in details.items() if not k.startswith("_")}
            return json_res(200, {
                "stock": clean_details,
                "prediction": prediction,
                "prediction_note": prediction_note,
                "news": news,
            })
        except MarketError as exc:
            return json_res(400, {"error": str(exc), "symbol": raw_sym})

    if route == "/api/dashboard":
        return json_res(200, build_dashboard())

    if route.startswith("/api/"):
        key = route[len("/api/"):]
        if key in ARTIFACTS:
            data, err, meta = read_artifact(key)
            if not meta["exists"]:
                return json_res(404, {"error": f"{meta['path']} was not found"})
            if err:
                return json_res(500, {"error": err})
            return json_res(200, data)

    if route in ("/", "/dashboard", "/dashboard.html"):
        html_path = ROOT / "dashboard.html"
        if not html_path.is_file():
            return json_res(404, {"error": "dashboard.html was not found"})
        return bytes_res(200, "text/html; charset=utf-8", html_path.read_bytes())

    return json_res(404, {"error": "Not found"})


def app(environ, start_response):
    """WSGI entrypoint for gunicorn (gthread)."""
    path = environ.get("PATH_INFO", "/")
    qs = environ.get("QUERY_STRING", "")
    full_path = f"{path}?{qs}" if qs else path
    body_bytes = b""
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > 0 and length <= 1_048_576 and environ.get("wsgi.input"):
        body_bytes = environ["wsgi.input"].read(length)
    status, headers, body = dispatch_request(environ.get("REQUEST_METHOD", "GET"), full_path, body_bytes=body_bytes)
    phrase = HTTPStatus(status).phrase
    start_response(f"{status} {phrase}", headers)
    return [body]


class Handler(BaseHTTPRequestHandler):
    def _handle(self):
        body_bytes = b""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > 0 and length <= 1_048_576:
            body_bytes = self.rfile.read(length)
        status, headers, body = dispatch_request(self.command, self.path, body_bytes=body_bytes)
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_HEAD(self):
        self._handle()

    def do_GET(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def do_DELETE(self):
        self._handle()

    def do_OPTIONS(self):
        self._handle()

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args), flush=True)


class AppServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    port_env = os.environ.get("PORT", "").strip()
    port = int(port_env) if port_env else 8000
    host = os.environ.get("APP_HOST", "0.0.0.0" if (port_env or os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT")) else "127.0.0.1")
    _db_connect().close()
    server = AppServer((host, port), Handler)
    print(f"Indian Stock & Day Trader Dashboard running at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server.", flush=True)
        server.server_close()
