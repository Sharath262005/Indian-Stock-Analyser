import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from _load import load

alerts = load("trader-alerts", "alerts")
entry = load("trader-entry", "entry")
exitp = load("trader-exit", "exit")
DT = datetime.datetime


def run(mod, argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = mod.main(argv)
    return code, out.getvalue()


def ts_ist(ist_text):
    utc = alerts.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def quote_json(sym, price, prev_close, when_ist="2026-10-19 09:40"):
    return {
        "chart": {
            "result": [{
                "meta": {
                    "symbol": sym,
                    "regularMarketPrice": price,
                    "previousClose": prev_close,
                    "regularMarketDayHigh": price + 2.0,
                    "regularMarketDayLow": price - 2.0,
                    "regularMarketTime": ts_ist(when_ist),
                    "currency": "INR",
                },
                "indicators": {"quote": [{"open": [prev_close + 1.0]}]},
            }],
            "error": None,
        }
    }


def india_chart():
    closes = [1295.0, 1298.0, 1300.0, 1305.0, 1306.0]
    highs = [1299.0, 1300.0, 1301.0, 1307.0, 1308.0]
    lows = [1292.0, 1295.0, 1297.0, 1300.0, 1303.0]
    vols = [10000, 12000, 11000, 15000, 13000]
    t0 = DT.strptime("2026-10-19 09:15", "%Y-%m-%d %H:%M")
    stamps = [ts_ist((t0 + datetime.timedelta(minutes=5 * i)).strftime("%Y-%m-%d %H:%M")) for i in range(len(closes))]
    return {
        "chart": {
            "result": [{
                "meta": {"symbol": "RELIANCE.NS", "regularMarketTime": ts_ist("2026-10-19 09:40"), "dataGranularity": "5m"},
                "timestamp": stamps,
                "indicators": {"quote": [{"open": closes, "high": highs, "low": lows, "close": closes, "volume": vols}]},
            }],
            "error": None,
        }
    }


class IndiaAlertsCalendarAndUrls(unittest.TestCase):
    def test_urls_and_stooq_guard(self):
        self.assertIn("/RELIANCE.NS?", alerts.yahoo_url("RELIANCE.NS"))
        self.assertIn("/TCS.BO?", alerts.yahoo_url("TCS.BO"))
        self.assertIn("/BAJAJ-AUTO.NS?", alerts.yahoo_url("BAJAJ-AUTO.NS"))
        self.assertIn("/M%26M.NS?", alerts.yahoo_url("M&M.NS"))
        self.assertIn("/^NSEI?", alerts.yahoo_url("^NSEI"))
        self.assertIn("/BRK-B?", alerts.yahoo_url("BRK.B"))
        quotes, errors = alerts.get_quotes(["RELIANCE.NS"], source="stooq")
        self.assertEqual(quotes, {})
        self.assertIn("Stooq supports US tickers only", errors[0])

    def test_ist_clock_and_nse_holidays(self):
        code, text = run(alerts, ["clock", "--now", "2026-10-19 09:30"])
        self.assertEqual(code, 0)
        self.assertIn("IST 2026-10-19 09:30", text)
        self.assertIn("NSE OPEN", text)
        for day, name in (("2026-10-02 10:00", "Gandhi Jayanti"), ("2026-10-20 10:00", "Dussehra"),
                          ("2027-10-29 10:00", "Diwali Laxmi Pujan")):
            code, text = run(alerts, ["clock", "--now", day])
            self.assertEqual(code, 1)
            self.assertIn(name, text)
        st = alerts.market_status(alerts.parse_now("2026-10-19 09:00", market="in"), market="in")
        self.assertEqual(st["next_open"], "2026-10-19 09:15")
        st_after = alerts.market_status(alerts.parse_now("2026-10-19 15:30", market="in"), market="in")
        self.assertFalse(st_after["open"])
        self.assertEqual(st_after["next_open"], "2026-10-21 09:15")  # skips Dussehra 2026-10-20

    def test_india_rules_inr_and_ist_messages(self):
        now = alerts.parse_now("2026-10-19 09:40", market="in")
        status = alerts.market_status(now, market="in")
        rules = [
            {"id": "bell", "type": "opening_bell"},
            {"id": "rel-stop", "symbol": "RELIANCE.NS", "type": "stop", "price": 1296.5},
            {"id": "tcs-move", "symbol": "TCS.BO", "type": "pct_move", "pct": 2},
        ]
        quotes = {
            "RELIANCE.NS": {"symbol": "RELIANCE.NS", "price": 1295.0, "prev_close": 1300.0},
            "TCS.BO": {"symbol": "TCS.BO", "price": 4100.0, "prev_close": 4000.0},
        }
        rings, state = alerts.evaluate(rules, quotes, status, {}, now, market="in")
        self.assertEqual([r["id"] for r in rings], ["bell", "rel-stop", "tcs-move"])
        self.assertIn("NSE is open", rings[0]["message"])
        self.assertIn("₹1295.00", rings[1]["message"])
        self.assertIn("₹1296.50", rings[1]["message"])
        self.assertIn("₹4100.00", rings[2]["message"])
        rings_again, _ = alerts.evaluate(rules, quotes, status, state, now, market="in")
        self.assertEqual(rings_again, [])


class IndiaAlertsCliAndChain(unittest.TestCase):
    def test_quote_offline_m_and_m_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "yahoo-M&M.NS.json"), "w", encoding="utf-8") as fh:
                json.dump(quote_json("M&M.NS", 3120.5, 3050.0), fh)
            prices_path = os.path.join(tmp, "prices.json")
            code, text = run(alerts, ["quote", "M&M.NS", "--offline", tmp, "--write", prices_path,
                                      "--now", "2026-10-19 09:41"])
            self.assertEqual(code, 0)
            self.assertIn("M&M.NS", text)
            self.assertIn("₹3120.50", text)
            with open(prices_path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["prices"]["M&M.NS"], 3120.5)

    def test_add_from_plan_ignores_default_us_config(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.mkdir("trader")
                with open(os.path.join("trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"max_order_usd": 4000, "flat_by": "15:55"}, fh)
                plan = {"market": "in", "symbol": "RELIANCE.NS", "date": "2026-10-19",
                        "stop": 1296.5, "stop_label": "opening-range midpoint",
                        "target": 1322.0, "target_label": "2R (two times the risk)"}
                with open(os.path.join("trader", "plan.json"), "w", encoding="utf-8") as fh:
                    json.dump(plan, fh)
                code, text = run(alerts, ["add", "--from-plan"])
                self.assertEqual(code, 0, text)
                with open(os.path.join("trader", "alerts.json"), encoding="utf-8") as fh:
                    doc = json.load(fh)
                self.assertEqual(doc["market"], "in")
                flat = [r for r in doc["rules"] if r["type"] == "time"][0]
                self.assertEqual(flat["at"], "15:15")
            finally:
                os.chdir(cwd)

    def test_entry_exit_alerts_chain_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.mkdir("trader")
                chart_path = os.path.join(tmp, "RELIANCE.NS.json")
                with open(chart_path, "w", encoding="utf-8") as fh:
                    json.dump(india_chart(), fh)
                qdir = os.path.join(tmp, "quotes")
                os.mkdir(qdir)
                with open(os.path.join(qdir, "yahoo-RELIANCE.NS.json"), "w", encoding="utf-8") as fh:
                    json.dump(quote_json("RELIANCE.NS", 1310.0, 1290.0), fh)

                self.assertEqual(run(entry, ["check", "RELIANCE.NS", "--offline", chart_path,
                                             "--now", "2026-10-19 09:35", "--write"])[0], 0)
                self.assertEqual(run(exitp, ["plan", "--stop", "or-mid", "--target", "2R",
                                             "--now", "2026-10-19 09:36", "--write"])[0], 0)
                self.assertEqual(run(alerts, ["add", "--from-plan"])[0], 0)
                code, quiet = run(alerts, ["check", "--offline", qdir, "--now", "2026-10-19 09:40"])
                self.assertEqual(code, 1)
                self.assertIn("NSE OPEN (2026-10-19 09:40 IST", quiet)
                self.assertIn("RELIANCE.NS ₹1310.00", quiet)
                code, flat = run(alerts, ["check", "--offline", qdir, "--now", "2026-10-19 15:15"])
                self.assertEqual(code, 0)
                self.assertIn("ALERT Flat by close: it is 15:15 IST", flat)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
