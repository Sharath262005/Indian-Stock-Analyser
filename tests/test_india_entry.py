import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import load

entry = load("trader-entry", "entry")
DT = datetime.datetime
D = datetime.date


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = entry.main(argv)
    return code, out.getvalue(), err.getvalue()


def ts_ist(ist_text):
    utc = entry.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def india_chart(day="2026-10-19", symbol="RELIANCE.NS", closes=None, highs=None, lows=None,
                vols=None, data_time_ist=None):
    # 09:15, 09:20, 09:25 (OR high = 1301.0), 09:30 closes at 1305.0 (triggers at 09:35 AM IST)
    closes = closes or [1295.0, 1298.0, 1300.0, 1305.0, 1306.0]
    highs = highs or [1299.0, 1300.0, 1301.0, 1307.0, 1308.0]
    lows = lows or [1292.0, 1295.0, 1297.0, 1300.0, 1303.0]
    vols = vols or [10000, 12000, 11000, 15000, 13000]
    t0 = DT.strptime(day + " 09:15", "%Y-%m-%d %H:%M")
    stamps = [ts_ist((t0 + datetime.timedelta(minutes=5 * i)).strftime("%Y-%m-%d %H:%M")) for i in range(len(closes))]
    rmt = ts_ist(data_time_ist) if data_time_ist else (stamps[-1] + 300)
    return {
        "chart": {
            "result": [{
                "meta": {
                    "symbol": symbol,
                    "regularMarketTime": rmt,
                    "previousClose": 1290.0,
                    "dataGranularity": "5m",
                },
                "timestamp": stamps,
                "indicators": {
                    "quote": [{
                        "open": list(closes),
                        "high": list(highs),
                        "low": list(lows),
                        "close": list(closes),
                        "volume": list(vols),
                    }]
                },
            }],
            "error": None,
        }
    }


class IndiaSymbols(unittest.TestCase):
    def test_indian_symbols_and_url_encoding(self):
        self.assertEqual(entry.yahoo_symbol("RELIANCE.NS"), "RELIANCE.NS")
        self.assertEqual(entry.yahoo_symbol("TCS.BO"), "TCS.BO")
        self.assertEqual(entry.yahoo_symbol("BAJAJ-AUTO.NS"), "BAJAJ-AUTO.NS")
        self.assertEqual(entry.yahoo_symbol("M&M.NS"), "M&M.NS")
        self.assertEqual(entry.yahoo_symbol("^NSEI"), "^NSEI")
        self.assertEqual(entry.yahoo_symbol("BRK.B"), "BRK-B")
        self.assertIn("/M%26M.NS?", entry.chart_path("M&M.NS", "1d", "5m"))
        self.assertIn("/RELIANCE.NS?", entry.chart_path("RELIANCE.NS", "1d", "5m"))


class IndiaCalendarAndOrb(unittest.TestCase):
    def test_ist_and_nse_holidays(self):
        self.assertEqual(entry.parse_now("2026-10-19 09:35 IST", "in"), DT(2026, 10, 19, 4, 5))
        self.assertEqual(entry.trading_day(D(2026, 10, 2), "in")[0], False)
        self.assertIn("Gandhi Jayanti", entry.trading_day(D(2026, 10, 2), "in")[1])
        self.assertEqual(entry.trading_day(D(2026, 10, 20), "in")[0], False)
        self.assertIn("Dussehra", entry.trading_day(D(2026, 10, 20), "in")[1])
        self.assertEqual(entry.trading_day(D(2027, 10, 29), "in")[0], False)
        self.assertEqual(entry.next_open(D(2026, 10, 17), "in"), "2026-10-19 09:15")

    def test_orb_waiting_and_triggered_in_ist(self):
        doc = india_chart(data_time_ist="2026-10-19 09:40")
        ch = entry.parse_chart(json.dumps(doc), "RELIANCE.NS")
        w = entry.evaluate(ch, entry.parse_now("2026-10-19 09:34:59", "in"), market="in")
        self.assertEqual(w["status"], "waiting")
        self.assertEqual(w["forming"]["bar_start"], "09:30")
        r = entry.evaluate(ch, entry.parse_now("2026-10-19 09:35", "in"), market="in")
        self.assertEqual(r["status"], "triggered")
        self.assertEqual(r["opening_range"]["high"], 1301.0)
        self.assertEqual(r["opening_range"]["low"], 1292.0)
        self.assertEqual(r["trigger"]["time"], "9:35 AM")
        self.assertEqual(r["trigger"]["bar_start"], "09:30")
        self.assertEqual(r["trigger"]["bar_index"], 3)
        self.assertEqual(r["trigger"]["price"], 1305.0)
        text = "\n".join(entry.describe(r))
        self.assertIn("IST", text)
        self.assertIn("₹1,305.00", text)

    def test_expiry_at_1500_ist_default(self):
        closes = [1295.0] * 75
        highs = [1300.0] * 75
        lows = [1290.0] * 75
        ch = entry.parse_chart(json.dumps(india_chart(closes=closes, highs=highs, lows=lows, data_time_ist="2026-10-19 15:30")), "RELIANCE.NS")
        self.assertEqual(entry.evaluate(ch, entry.parse_now("2026-10-19 14:59", "in"), market="in")["status"], "waiting")
        exp = entry.evaluate(ch, entry.parse_now("2026-10-19 15:00", "in"), market="in")
        self.assertEqual(exp["status"], "expired")
        self.assertIn("15:00", exp["reason"])


class IndiaCliAndWatch(unittest.TestCase):
    def test_check_default_india_write_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart_path = os.path.join(tmp, "RELIANCE.NS.json")
            out_path = os.path.join(tmp, "entry.json")
            cfg_path = os.path.join(tmp, "missing-config.json")
            with open(chart_path, "w", encoding="utf-8") as fh:
                json.dump(india_chart(data_time_ist="2026-10-19 09:40"), fh)
            code, text, err = run(["check", "RELIANCE.NS", "--offline", chart_path, "--config", cfg_path,
                                   "--now", "2026-10-19 09:35", "--write", out_path])
            self.assertEqual(code, 0, err)
            self.assertIn("IST", text)
            self.assertIn("₹1,305.00", text)
            with open(out_path, encoding="utf-8") as fh:
                saved = json.load(fh)
            self.assertEqual(saved["market"], "in")
            self.assertEqual(saved["symbol"], "RELIANCE.NS")
            self.assertEqual(saved["checked_at"], "2026-10-19T04:05:00Z")

    def test_watchlist_india_formatting(self):
        with tempfile.TemporaryDirectory() as tmp:
            charts = os.path.join(tmp, "charts")
            os.mkdir(charts)
            with open(os.path.join(charts, "BAJAJ-AUTO.NS.json"), "w", encoding="utf-8") as fh:
                json.dump(india_chart(symbol="BAJAJ-AUTO.NS", data_time_ist="2026-10-19 09:40"), fh)
            wl = os.path.join(tmp, "watchlist.json")
            cfg_path = os.path.join(tmp, "missing-config.json")
            with open(wl, "w", encoding="utf-8") as fh:
                json.dump({"hits": [{"symbol": "BAJAJ-AUTO.NS"}]}, fh)
            code, text, err = run(["watchlist", "--offline", charts, "--watchlist", wl, "--config", cfg_path,
                                   "--now", "2026-10-19 09:35"])
            self.assertEqual(code, 0, err)
            self.assertIn("BAJAJ-AUTO.NS", text)
            self.assertIn("triggered", text)
            self.assertIn("₹1,305.00", text)

    def test_read_config_ignores_default_us_config_for_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.makedirs(os.path.join(tmp, "trader"))
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"max_order_usd": 4000, "no_entries_before": "09:45", "no_entries_after": "15:30"}, fh)
                os.chdir(tmp)
                cfg_in = entry.read_config("trader/config.json", market="in")
                self.assertEqual(cfg_in, {"no_entries_before": "09:30", "no_entries_after": "15:00"})
                cfg_us = entry.read_config("trader/config.json", market="us")
                self.assertEqual(cfg_us, {"no_entries_before": "09:45", "no_entries_after": "15:30"})
                # Explicit market="in" config is honored.
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"market": "in", "no_entries_before": "09:40", "no_entries_after": "14:45"}, fh)
                cfg_custom = entry.read_config("trader/config.json", market="in")
                self.assertEqual(cfg_custom, {"no_entries_before": "09:40", "no_entries_after": "14:45"})
            finally:
                os.chdir(cwd)

    def test_watch_loop_in_ist_from_preopen(self):
        ch = entry.parse_chart(json.dumps(india_chart(data_time_ist="2026-10-19 09:40")), "RELIANCE.NS")
        clock = entry.SimClock(entry.parse_now("2026-10-19 09:00", "in"))
        lines = []
        opts = {"setup": "orb", "or_minutes": 15, "interval": "5m", "level": None, "min_volume_x": None, "cfg": None, "market": "in"}

        def provider(now):
            nts = entry.ts_of(now)
            return dict(ch, bars=[b for b in ch["bars"] if b["t"] <= nts], data_time=nts)

        code, res = entry.watch_loop(provider, clock.now, clock.sleep, lines.append, opts, every=30)
        self.assertEqual(code, 0)
        self.assertEqual(res["trigger"]["time"], "9:35 AM")
        self.assertIn("IST", lines[0])
        self.assertIn("₹1,305.00", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
