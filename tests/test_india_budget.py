import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import ROOT, load

size = load("trader-budget", "size")
entry = load("trader-entry", "entry")
exitp = load("trader-exit", "exit")
risk = load("trader-risk", "check")

INDIA_CFG_PATH = os.path.join(ROOT, "trader-budget", "config.india.example.json")
DT = datetime.datetime


def run(mod, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = mod.main(argv)
    return code, out.getvalue(), err.getvalue()


def india_cfg(**over):
    with open(INDIA_CFG_PATH, encoding="utf-8") as fh:
        c = json.load(fh)
    c.update(over)
    return c


def india_plan(**over):
    p = {
        "created_by": "trader-exit",
        "market": "in",
        "symbol": "RELIANCE.NS",
        "side": "buy",
        "date": "2026-10-19",
        "setup": "orb",
        "entry": 1305.0,
        "entry_time": "9:35 AM",
        "entry_bar": 3,
        "interval": "5m",
        "opening_range": {"high": 1301.0, "low": 1292.0, "minutes": 15},
        "stop": 1296.5,
        "stop_rule": "or_mid",
        "stop_label": "opening-range midpoint",
        "target": 1322.0,
        "target_r": 2.0,
        "target_label": "2R (two times the risk)",
        "risk_per_share": 8.5,
        "reward_risk": 2.0,
        "flat_by": "15:15",
    }
    p.update(over)
    return p


def ts_ist(ist_text):
    utc = entry.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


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


class IndiaBudgetSizing(unittest.TestCase):
    def test_india_config_example_schema(self):
        c = india_cfg()
        self.assertEqual(c["market"], "in")
        self.assertEqual(c["budget"], 100000)
        self.assertEqual((c["min_order_inr"], c["max_order_inr"]), (100, 50000))
        self.assertEqual((c["max_loss_per_trade_inr"], c["max_daily_loss_inr"]), (1000, 3000))
        self.assertEqual((c["no_entries_before"], c["no_entries_after"], c["flat_by"]), ("09:30", "15:00", "15:15"))
        self.assertIs(c["fractional"], False)
        self.assertEqual(c["broker"], "paper")
        self.assertIs(c["paper"], True)

    def test_inr_sizing_max_order_max_loss_and_refusal(self):
        # Tight stop (₹8.50 risk): max loss allows 117 shares, max order ₹50,000 caps at 38 shares (₹49,590)
        s = size.size_trade(india_plan(), india_cfg(), today="2026-10-19")
        self.assertEqual(s["market"], "in")
        self.assertEqual((s["qty"], s["bound_by"], s["cost"], s["max_loss"]), (38, "max order", 49590.0, 323.0))
        self.assertEqual(s["max_loss_per_trade_inr"], 1000.0)
        # Wide stop (₹120 risk): max loss ₹1,000 binds at 8 shares (₹960)
        s2 = size.size_trade(india_plan(stop=1185.0, target=1545.0), india_cfg(), today="2026-10-19")
        self.assertEqual((s2["qty"], s2["bound_by"], s2["max_loss"]), (8, "max loss", 960.0))
        # Too-wide stop (₹1,105 risk > ₹1,000 max loss): zero shares plain refusal
        s3 = size.size_trade(india_plan(stop=200.0, target=2500.0), india_cfg(), today="2026-10-19")
        self.assertEqual(s3["qty"], 0)
        self.assertIn("₹1,000 max loss per trade", s3["refusal"])
        self.assertIsNone(size.bracket_order(s3))

    def test_load_config_ignores_default_us_config_for_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.makedirs(os.path.join(tmp, "trader"))
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"budget": 5000, "max_order_usd": 4000, "max_loss_per_trade_usd": 50,
                               "flat_by": "15:55"}, fh)
                os.chdir(tmp)
                c_in = size.load_config("trader/config.json", market="in")
                self.assertIsNone(c_in["budget"])
                self.assertEqual(c_in["max_loss_per_trade_inr"], 1000)
                self.assertEqual(c_in["flat_by"], "15:15")
                c_us = size.load_config("trader/config.json", market="us")
                self.assertEqual(c_us["budget"], 5000)
                self.assertEqual(c_us["max_loss_per_trade_usd"], 50)
            finally:
                os.chdir(cwd)

    def test_weights_mode_india_whole_shares(self):
        rows = size.parse_weights({"RELIANCE.NS": 50, "TCS.BO": 30, "BAJAJ-AUTO.NS": 20})
        prices = {"RELIANCE.NS": 1300.0, "TCS.BO": 3900.0, "BAJAJ-AUTO.NS": 9000.0}
        res = size.size(rows, india_cfg(max_position_pct=60), prices=prices, market="in")
        self.assertEqual(res["market"], "in")
        self.assertTrue(res["whole_shares"])
        orders = size.orders_from(res, "NSE basket")
        self.assertTrue(all("qty" in o and "notional" not in o for o in orders))
        text = size.report(res, orders, "NSE basket")
        self.assertIn("₹100,000", text)
        self.assertIn("RELIANCE.NS", text)
        self.assertIn("BAJAJ-AUTO.NS", text)


class IndiaChain(unittest.TestCase):
    def test_entry_exit_budget_risk_chain_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.mkdir("trader")
                chart_path = os.path.join(tmp, "RELIANCE.NS.json")
                with open(chart_path, "w", encoding="utf-8") as fh:
                    json.dump(india_chart(), fh)
                with open(os.path.join("trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump(india_cfg(), fh)

                code, _, err = run(entry, ["check", "RELIANCE.NS", "--offline", chart_path,
                                           "--now", "2026-10-19 09:35", "--write"])
                self.assertEqual(code, 0, err)
                code, _, err = run(exitp, ["plan", "--stop", "or-mid", "--target", "2R",
                                           "--now", "2026-10-19 09:36", "--write"])
                self.assertEqual(code, 0, err)
                code, b_text, err = run(size, ["--now", "2026-10-19 09:37", "--write"])
                self.assertEqual(code, 0, err)
                self.assertIn("Size: 38 shares of RELIANCE.NS = ₹49,590 at 1305.00", b_text)
                self.assertIn("Flat by 15:15 IST", b_text)
                with open(os.path.join("trader", "orders.json"), encoding="utf-8") as fh:
                    orders_doc = json.load(fh)
                self.assertEqual(orders_doc["market"], "in")
                code, r_text, err = run(risk, ["--now", "2026-10-19 09:38", "--no-write"])
                self.assertEqual(code, 0, err)
                self.assertIn("PASS  #1 buy RELIANCE.NS 38 shares, entry", r_text)
                self.assertIn("1 passed, 0 blocked at 2026-10-19 09:38 IST", r_text)
                self.assertIn("₹50,410", r_text)
            finally:
                os.chdir(cwd)

    def test_price_fresh_and_stale_notes_in_ist(self):
        with tempfile.TemporaryDirectory() as tmp:
            p_path = os.path.join(tmp, "plan.json")
            pr_path = os.path.join(tmp, "prices.json")
            with open(p_path, "w", encoding="utf-8") as fh:
                json.dump(india_plan(), fh)
            # 2026-10-19 09:40 IST = 2026-10-19T04:10:00Z
            with open(pr_path, "w", encoding="utf-8") as fh:
                json.dump({"as_of": "2026-10-19T04:10:00Z", "prices": {"RELIANCE.NS": 1310.0},
                           "detail": {"RELIANCE.NS": {"time": "2026-10-19T04:10:00Z"}}}, fh)
            code, text, _ = run(size, ["--plan", p_path, "--config", INDIA_CFG_PATH, "--prices", pr_path,
                                       "--portfolio", os.path.join(tmp, "none"), "--now", "2026-10-19 09:45", "--json"])
            out = json.loads(text)
            self.assertEqual(code, 1)  # at 1310.00, reward:risk drops to 0.89 (< 1.0)
            self.assertIn("0.89", out["sizing"]["refusal"])
            self.assertIn("09:40 IST", out["notes"][0])
            code, stale_text, _ = run(size, ["--plan", p_path, "--config", INDIA_CFG_PATH, "--prices", pr_path,
                                             "--portfolio", os.path.join(tmp, "none"), "--now", "2026-10-19 10:30", "--json"])
            self.assertEqual(code, 0)
            self.assertIn("IST", json.loads(stale_text)["notes"][0])


if __name__ == "__main__":
    unittest.main()
