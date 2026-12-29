import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import load

scan = load("trader-scanner", "scan")

DT = datetime.datetime
D = datetime.date


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = scan.main(argv)
    return code, out.getvalue(), err.getvalue()


def ts_ist(ist_text):
    utc = scan.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def india_bars_series(day, closes, highs=None, lows=None, start="09:15", symbol="RELIANCE.NS"):
    t0 = DT.strptime(day + " " + start, "%Y-%m-%d %H:%M")
    t = [ts_ist((t0 + datetime.timedelta(minutes=5 * i)).strftime("%Y-%m-%d %H:%M")) for i in range(len(closes))]
    return {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": symbol},
                    "timestamp": t,
                    "indicators": {
                        "quote": [
                            {
                                "close": list(closes),
                                "high": list(highs or [c + 1.0 if c is not None else None for c in closes]),
                                "low": list(lows or [c - 1.0 if c is not None else None for c in closes]),
                                "open": list(closes),
                                "volume": [5000] * len(closes),
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


class IndiaSymbolsAndYahoo(unittest.TestCase):
    def test_indian_suffixes_preserved(self):
        self.assertEqual(scan.to_yahoo("RELIANCE.NS"), "RELIANCE.NS")
        self.assertEqual(scan.to_yahoo("TCS.BO"), "TCS.BO")
        self.assertEqual(scan.to_yahoo("BAJAJ-AUTO.NS"), "BAJAJ-AUTO.NS")
        self.assertEqual(scan.to_yahoo("M&M.NS"), "M&M.NS")
        self.assertEqual(scan.to_yahoo("^NSEI"), "^NSEI")
        self.assertEqual(scan.to_yahoo("BRK.B"), "BRK-B")

    def test_parse_spark_preserves_indian_tickers(self):
        doc = {
            "spark": {
                "result": [
                    {
                        "symbol": "BAJAJ-AUTO.NS",
                        "response": [{"timestamp": [ts_ist("2026-10-19 15:30")], "indicators": {"quote": [{"close": [9800.0]}]}}],
                    },
                    {
                        "symbol": "RELIANCE.NS",
                        "response": [{"timestamp": [ts_ist("2026-10-19 15:30")], "indicators": {"quote": [{"close": [1280.0]}]}}],
                    },
                ],
                "error": None,
            }
        }
        parsed = scan.parse_spark(doc)
        self.assertIn("BAJAJ-AUTO.NS", parsed)
        self.assertIn("RELIANCE.NS", parsed)


class IndiaUniverse(unittest.TestCase):
    def test_parse_nse_equity_csv(self):
        csv_text = (
            "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n"
            "RELIANCE,Reliance Industries Limited, EQ, 29-NOV-1995, 10, 1, INE002A01018, 10\n"
            "BAJAJ-AUTO,Bajaj Auto Limited, EQ, 26-MAY-2008, 10, 1, INE917I01010, 10\n"
            "SOMETHING,Some T2T Stock, BE, 01-JAN-2020, 10, 1, INE000000001, 10\n"
        )
        kept, counts = scan.build_india_universe(csv_text)
        self.assertEqual(kept, [("BAJAJ-AUTO.NS", "Bajaj Auto Limited"), ("RELIANCE.NS", "Reliance Industries Limited")])
        self.assertEqual(counts["rows"], 3)
        self.assertEqual(counts["series BE"], 1)

        kept_be, _ = scan.build_india_universe(csv_text, include_be=True)
        self.assertEqual(len(kept_be), 3)

    def test_builtin_universe_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "universe.txt")
            code, text, err = run(["universe", "--builtin", "--out", out])
            self.assertEqual(code, 0, err)
            self.assertIn("curated NSE liquid universe", text)
            with open(out, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            self.assertIn("RELIANCE.NS|Reliance Industries Limited", lines)
            self.assertIn("BAJAJ-AUTO.NS|Bajaj Auto Limited", lines)


class IndiaTimeAndOrb(unittest.TestCase):
    def test_ist_conversion_and_nse_holidays(self):
        # 2026-10-19 09:15 IST == 03:45 UTC
        self.assertEqual(scan.parse_now("2026-10-19 09:15", "in"), DT(2026, 10, 19, 3, 45))
        self.assertEqual(scan.trading_day(D(2026, 10, 2), "in")[0], False)
        self.assertIn("Gandhi Jayanti", scan.trading_day(D(2026, 10, 2), "in")[1])
        self.assertEqual(scan.trading_day(D(2026, 10, 20), "in")[0], False)
        self.assertIn("Dussehra", scan.trading_day(D(2026, 10, 20), "in")[1])
        self.assertEqual(scan.trading_day(D(2027, 10, 29), "in")[0], False)
        self.assertEqual(scan.session(D(2026, 10, 19), "in"), (datetime.time(9, 15), datetime.time(15, 30)))

    def test_orb_timing_and_breakout_in_ist(self):
        # Range bars: 09:15, 09:20, 09:25 (max high = 1301.0); 09:30 bar closes at 09:35 at 1305.0
        closes = [1295.0, 1298.0, 1300.0, 1305.0, 1306.0]
        highs = [1299.0, 1300.0, 1301.0, 1307.0, 1308.0]
        lows = [1292.0, 1295.0, 1297.0, 1300.0, 1303.0]
        bundle = {"RELIANCE.NS": india_bars_series("2026-10-19", closes, highs=highs, lows=lows)}
        with tempfile.TemporaryDirectory() as tmp:
            fpath = os.path.join(tmp, "india5m.json")
            wl = os.path.join(tmp, "watchlist.json")
            with open(fpath, "w", encoding="utf-8") as fh:
                json.dump(bundle, fh)
            # 09:34 IST is before first post-range bar close (09:35 IST)
            code, _, err = run(["orb", "--offline", fpath, "--now", "2026-10-19 09:34", "--no-write"])
            self.assertEqual(code, 1)
            self.assertIn("9:35 AM", err)
            # 09:35 IST triggers on the 09:30 bar
            code, text, err = run(["orb", "--offline", fpath, "--now", "2026-10-19 09:35", "--out", wl])
            self.assertEqual(code, 0, err)
            self.assertIn("IST", text)
            self.assertIn("RELIANCE.NS", text)
            self.assertIn("₹1,305.00", text)
            with open(wl, encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertEqual(doc["market"], "in")
            self.assertEqual(doc["as_of"], "2026-10-19 09:35 IST")
            self.assertEqual(doc["hits"][0]["at"], "9:35 AM")
            self.assertEqual(doc["hits"][0]["bar_start"], "09:30")

    def test_daily_india_cli_uses_inr_and_ist(self):
        # 35 complete daily closes ending 2026-10-16, last close breaks 20-day high
        start = D(2026, 8, 31)
        t = []
        c = []
        d = start
        idx = 0
        while len(c) < 35:
            if d.weekday() < 5:
                t.append(ts_ist(d.isoformat() + " 15:30"))
                c.append(1200.0 + idx if idx < 34 else 1350.0)
                idx += 1
            d += datetime.timedelta(days=1)
        bundle = {
            "RELIANCE.NS": {
                "chart": {
                    "result": [
                        {
                            "meta": {
                                "symbol": "RELIANCE.NS",
                                "regularMarketPrice": 1350.0,
                                "regularMarketVolume": 4500000,
                            },
                            "timestamp": t,
                            "indicators": {"quote": [{"close": c}]},
                        }
                    ],
                    "error": None,
                }
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            fpath = os.path.join(tmp, "daily.json")
            wl = os.path.join(tmp, "watchlist.json")
            with open(fpath, "w", encoding="utf-8") as fh:
                json.dump(bundle, fh)
            code, text, err = run(["daily", "--offline", fpath, "--now", "2026-10-19 09:00", "--out", wl])
            self.assertEqual(code, 0, err)
            self.assertIn("IST", text)
            self.assertIn("₹1,350.00", text)
            with open(wl, encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertEqual(doc["market"], "in")
            self.assertEqual(doc["hits"][0]["symbol"], "RELIANCE.NS")
            self.assertIn("breakout_20d", doc["hits"][0]["setups"])


if __name__ == "__main__":
    unittest.main()
