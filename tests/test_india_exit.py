import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

from _load import load

exitp = load("trader-exit", "exit")
entry = load("trader-entry", "entry")
DT = datetime.datetime
D = datetime.date


def run(mod, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = mod.main(argv)
    return code, out.getvalue(), err.getvalue()


def ts_ist(ist_text):
    utc = exitp.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def india_chart(day="2026-10-19", symbol="RELIANCE.NS", closes=None, highs=None, lows=None,
                vols=None, data_time_ist=None):
    # 09:15, 09:20, 09:25 (OR high = 1301.0, low = 1292.0), 09:30 closes at 1305.0 (triggers 09:35 AM IST)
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


class IndiaSymbolsAndCurrency(unittest.TestCase):
    def test_indian_symbols_and_url_encoding(self):
        self.assertEqual(exitp.yahoo_symbol("RELIANCE.NS"), "RELIANCE.NS")
        self.assertEqual(exitp.yahoo_symbol("TCS.BO"), "TCS.BO")
        self.assertEqual(exitp.yahoo_symbol("BAJAJ-AUTO.NS"), "BAJAJ-AUTO.NS")
        self.assertEqual(exitp.yahoo_symbol("M&M.NS"), "M&M.NS")
        self.assertEqual(exitp.yahoo_symbol("^NSEI"), "^NSEI")
        self.assertEqual(exitp.yahoo_symbol("BRK.B"), "BRK-B")
        self.assertIn("/M%26M.NS?", exitp.chart_path("M&M.NS", "1d", "5m"))

    def test_currency_parsing_and_inr_math(self):
        self.assertEqual(exitp.D("₹1,305.50"), Decimal("1305.50"))
        self.assertEqual(exitp.parse_stop("price:₹1,290.00"), ("price", Decimal("1290.00")))
        self.assertEqual(exitp.parse_target("price:₹1,350"), ("price", Decimal("1350")))
        self.assertEqual(exitp.money(1305.5, "in"), "₹1,305.50")
        p = exitp.compute(1305.0, "or_mid", None, "r", Decimal("1"), 1301.0, 1292.0, market="in")
        self.assertEqual((p["stop"], p["risk"], p["target"]), (Decimal("1296.50"), Decimal("8.50"), Decimal("1313.50")))
        self.assertIn("₹1,301.00", p["stop_detail"])
        self.assertIn("₹1,292.00", p["stop_detail"])
        with self.assertRaises(exitp.PlanError) as cm:
            exitp.compute(1305.0, "price", Decimal("1304.90"), "r", Decimal("2"), market="in")
        self.assertIn("₹", str(cm.exception))
        self.assertIn("too tight to survive the spread", str(cm.exception))


class IndiaCalendarAndConfig(unittest.TestCase):
    def test_ist_and_nse_holidays(self):
        self.assertEqual(exitp.parse_now("2026-10-19 09:35 IST", "in"), DT(2026, 10, 19, 4, 5))
        self.assertEqual(exitp.session(D(2026, 10, 19), "in"), (datetime.time(9, 15), datetime.time(15, 30)))
        self.assertIsNone(exitp.session(D(2026, 10, 2), "in"))
        self.assertIsNone(exitp.session(D(2026, 10, 20), "in"))
        self.assertIsNone(exitp.session(D(2027, 10, 29), "in"))

    def test_flat_by_1515_default_and_refusals(self):
        fb, note = exitp.resolve_flat_by(D(2026, 10, 19), None, exitp.INDIA_DEFAULTS, datetime.time(9, 35), market="in")
        self.assertEqual((fb, note), ("15:15", ""))
        with self.assertRaises(exitp.PlanError) as cm:
            exitp.resolve_flat_by(D(2026, 10, 19), "15:30", exitp.INDIA_DEFAULTS, datetime.time(9, 35), market="in")
        self.assertIn("after the 3:30 PM close", str(cm.exception))
        with self.assertRaises(exitp.PlanError) as cm:
            exitp.resolve_flat_by(D(2026, 10, 19), None, exitp.INDIA_DEFAULTS, datetime.time(15, 16), market="in")
        self.assertIn("no time left to hold it", str(cm.exception))

    def test_read_config_ignores_default_us_config_for_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.makedirs(os.path.join(tmp, "trader"))
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"max_order_usd": 4000, "flat_by": "15:55", "min_reward_risk": 2.0}, fh)
                os.chdir(tmp)
                self.assertEqual(exitp.read_config("trader/config.json", market="in"),
                                 {"flat_by": "15:15", "min_reward_risk": 1.0})
                self.assertEqual(exitp.read_config("trader/config.json", market="us"),
                                 {"flat_by": "15:55", "min_reward_risk": 2.0})
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"market": "in", "flat_by": "15:20", "min_reward_risk": 1.5}, fh)
                self.assertEqual(exitp.read_config("trader/config.json", market="in"),
                                 {"flat_by": "15:20", "min_reward_risk": 1.5})
            finally:
                os.chdir(cwd)


class IndiaCliEndToEnd(unittest.TestCase):
    def test_entry_to_plan_and_show_end_to_end_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.mkdir("trader")
                chart_path = os.path.join(tmp, "RELIANCE.NS.json")
                with open(chart_path, "w", encoding="utf-8") as fh:
                    json.dump(india_chart(data_time_ist="2026-10-19 09:40"), fh)
                code, _, err = run(entry, ["check", "RELIANCE.NS", "--offline", chart_path,
                                           "--now", "2026-10-19 09:35", "--write"])
                self.assertEqual(code, 0, err)
                code, text, err = run(exitp, ["plan", "--stop", "or-mid", "--target", "1R",
                                              "--now", "2026-10-19 09:36", "--write"])
                self.assertEqual(code, 0, err)
                with open(os.path.join("trader", "plan.json"), encoding="utf-8") as fh:
                    p = json.load(fh)
                self.assertEqual(p["market"], "in")
                self.assertEqual(p["symbol"], "RELIANCE.NS")
                self.assertEqual((p["entry"], p["stop"], p["target"], p["risk_per_share"], p["flat_by"]),
                                 (1305.0, 1296.5, 1313.5, 8.5, "15:15"))
                self.assertIn("Stop          ₹1,296.50  opening-range midpoint", text)
                self.assertIn("Target        ₹1,313.50  1R (one times the risk)", text)
                self.assertIn("Risk a share  ₹8.50 (0.65% of the entry)", text)
                self.assertIn("Flat by       15:15 IST", text)
                self.assertIn("not a guarantee", text)
                self.assertNotIn("pro" + "fit", text.lower())
                code, show_text, err = run(exitp, ["show", "--now", "2026-10-19 09:40"])
                self.assertEqual(code, 0, err)
                self.assertIn("₹1,313.50", show_text)
                self.assertIn("15:15 IST", show_text)
                self.assertNotIn("not today", show_text)
            finally:
                os.chdir(cwd)

    def test_atr_stop_india_offline_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            charts = os.path.join(tmp, "charts")
            os.mkdir(charts)
            with open(os.path.join(charts, "M&M.NS.json"), "w", encoding="utf-8") as fh:
                json.dump(india_chart(symbol="M&M.NS", data_time_ist="2026-10-19 09:40"), fh)
            cfg_path = os.path.join(tmp, "missing-config.json")
            code, text, err = run(exitp, ["plan", "--symbol", "M&M.NS", "--entry", "1305", "--or-high", "1301",
                                          "--or-low", "1292", "--date", "2026-10-19", "--time", "9:35 AM",
                                          "--entry-bar", "3", "--stop", "atr:1.5", "--offline", charts,
                                          "--config", cfg_path, "--now", "2026-10-19 09:36", "--json"])
            self.assertEqual(code, 0, err)
            p = json.loads(text)
            self.assertEqual(p["market"], "in")
            self.assertEqual(p["stop_rule"], "atr")
            self.assertEqual(p["atr_bars"], 4)
            self.assertIn("₹", p["stop_detail"])


if __name__ == "__main__":
    unittest.main()
