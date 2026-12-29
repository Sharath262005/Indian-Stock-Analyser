import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import ROOT, load

entry = load("trader-entry", "entry")
exitp = load("trader-exit", "exit")
size = load("trader-budget", "size")
risk = load("trader-risk", "check")
ticket = load("trader-broker", "ticket")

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


def ts_ist(ist_text):
    utc = entry.ist_to_utc(DT.strptime(ist_text, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def india_chart(symbol="RELIANCE.NS"):
    closes = [1295.0, 1298.0, 1300.0, 1305.0, 1306.0]
    highs = [1299.0, 1300.0, 1301.0, 1307.0, 1308.0]
    lows = [1292.0, 1295.0, 1297.0, 1300.0, 1303.0]
    vols = [10000, 12000, 11000, 15000, 13000]
    t0 = DT.strptime("2026-10-19 09:15", "%Y-%m-%d %H:%M")
    stamps = [ts_ist((t0 + datetime.timedelta(minutes=5 * i)).strftime("%Y-%m-%d %H:%M")) for i in range(len(closes))]
    return {
        "chart": {
            "result": [{
                "meta": {"symbol": symbol, "regularMarketTime": ts_ist("2026-10-19 09:40"), "dataGranularity": "5m"},
                "timestamp": stamps,
                "indicators": {"quote": [{"open": closes, "high": highs, "low": lows, "close": closes, "volume": vols}]},
            }],
            "error": None,
        }
    }


class IndiaExplicitYes(unittest.TestCase):
    def test_indian_symbols_accepted_and_cross_symbol_rejected(self):
        batch = ["RELIANCE.NS", "BAJAJ-AUTO.NS", "M&M.NS", "HDFCBANK.NS", "TCS.BO"]
        rel = {"symbol": "RELIANCE.NS", "side": "buy", "qty": "38", "type": "market", "time_in_force": "day"}
        mm = {"symbol": "M&M.NS", "side": "buy", "qty": "10", "type": "market", "time_in_force": "day"}
        bajaj = {"symbol": "BAJAJ-AUTO.NS", "side": "buy", "qty": "5", "type": "market", "time_in_force": "day"}

        for r in ("yes", "yes RELIANCE.NS", "yes 38 RELIANCE.NS", "Yes, RELIANCE.NS."):
            ok, why = ticket.parse_yes(r, rel, batch, market="in")
            self.assertTrue(ok, (r, why))

        for other in ("yes BAJAJ-AUTO.NS", "yes BAJAJ-AUTO.NS.", "yes M&M.NS", "yes, HDFCBANK.NS!", "yes TCS.BO"):
            ok, why = ticket.parse_yes(other, rel, batch, market="in")
            self.assertFalse(ok, (other, why))
            self.assertIn("names", why)

        self.assertTrue(ticket.parse_yes("yes 10 M&M.NS", mm, batch, market="in")[0])
        self.assertFalse(ticket.parse_yes("yes RELIANCE.NS", mm, batch, market="in")[0])
        self.assertTrue(ticket.parse_yes("yes 5 BAJAJ-AUTO.NS", bajaj, batch, market="in")[0])
        self.assertFalse(ticket.parse_yes("yes M&M.NS", bajaj, batch, market="in")[0])


class IndiaBrokerConfigAndFormat(unittest.TestCase):
    def test_default_us_config_ignored_for_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.makedirs(os.path.join(tmp, "trader"))
                with open(os.path.join(tmp, "trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"budget": 5000, "max_order_usd": 4000, "broker": "alpaca", "flat_by": "15:55"}, fh)
                os.chdir(tmp)
                self.assertEqual(ticket.load_config("trader/config.json", market="in"), {})
                self.assertEqual(ticket.load_config("trader/config.json", market="us")["broker"], "alpaca")
            finally:
                os.chdir(cwd)

    def test_paper_mode_never_claims_alpaca_and_uses_inr_ist(self):
        order = {"symbol": "RELIANCE.NS", "side": "buy", "qty": "38", "type": "market", "time_in_force": "day",
                 "order_class": "bracket", "take_profit_limit_price": "1322.00", "stop_loss_stop_price": "1296.50",
                 "plan": {"entry": 1305.0, "stop": 1296.5, "max_loss": 323.0}}
        fp = ticket.fingerprint(order)
        risk_doc = {"date": "2026-10-19", "market": "in",
                    "results": [{"fingerprint": fp, "verdict": "PASS", "kind": "entry", "reasons": []}]}
        text, ready = ticket.render(order, 1, 1, india_cfg(), risk_doc, {"orders": []}, "2026-10-19", market="in")
        self.assertTrue(ready)
        self.assertIn("Paper ticket (no live Indian broker connector)", text)
        self.assertIn("₹323", text)
        self.assertIn("No order is sent to NSE/BSE", text)
        self.assertNotIn("Claude will call place_stock_order", text)
        self.assertNotIn("Alpaca places the entry", text)
        j = ticket.ticket_json(order, 1, india_cfg(), risk_doc, {"orders": []}, "2026-10-19", market="in")
        self.assertEqual((j["market"], j["broker"], j["tool"], j["paper"]), ("in", "paper", "paper_ticket", True))


class IndiaFiveSkillChain(unittest.TestCase):
    def test_entry_exit_budget_risk_broker_paper_chain_india(self):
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

                self.assertEqual(run(entry, ["check", "RELIANCE.NS", "--offline", chart_path,
                                             "--now", "2026-10-19 09:35", "--write"])[0], 0)
                self.assertEqual(run(exitp, ["plan", "--stop", "or-mid", "--target", "2R",
                                             "--now", "2026-10-19 09:36", "--write"])[0], 0)
                self.assertEqual(run(size, ["--now", "2026-10-19 09:37", "--write"])[0], 0)
                self.assertEqual(run(risk, ["--now", "2026-10-19 09:38"])[0], 0)

                code, show_text, err = run(ticket, ["show", "--index", "1", "--now", "2026-10-19 09:39"])
                self.assertEqual(code, 0, err)
                self.assertIn("Paper ticket (no live Indian broker connector)", show_text)
                self.assertIn("BUY 38 RELIANCE.NS", show_text)
                self.assertIn("₹323", show_text)
                self.assertIn("READY: trader-risk PASS", show_text)

                code, bad_appr, _ = run(ticket, ["approve", "--index", "1", "--reply", "sure",
                                                 "--now", "2026-10-19 09:39"])
                self.assertEqual(code, 1)
                self.assertIn("Not recorded", bad_appr)
                self.assertFalse(os.path.exists(os.path.join("trader", "state", "broker.json")))

                with open(os.path.join("trader", "orders.json"), encoding="utf-8") as fh:
                    orders_doc = json.load(fh)
                code, appr_text, err = run(ticket, ["approve", "--index", "1", "--reply", "yes 38 RELIANCE.NS",
                                                    "--now", "2026-10-19 09:39"])
                self.assertEqual(code, 0, err)
                self.assertIn("Paper ticket mode", appr_text)
                self.assertIn("No order was sent to NSE/BSE", appr_text)

                code, res_text, err = run(ticket, ["result", "--index", "1", "--status", "placed",
                                                   "--filled-qty", "38", "--filled-price", "1305.00",
                                                   "--now", "2026-10-19 09:40"])
                self.assertEqual(code, 0, err)
                self.assertIn("Recorded order 1 as placed", res_text)

                with open(os.path.join("trader", "state", "broker.json"), encoding="utf-8") as fh:
                    st = json.load(fh)
                self.assertEqual(st["orders"][0]["at"], "2026-10-19T09:39:00+05:30")
                self.assertEqual(st["orders"][0]["market"], "in")
                self.assertEqual(st["orders"][1]["status"], "placed")
                self.assertEqual(st["orders"][2]["status"], "filled")

                code, log_text, err = run(ticket, ["log", "--now", "2026-10-19 09:45"])
                self.assertEqual(code, 0, err)
                self.assertIn("max loss ₹323", log_text)
                self.assertIn("1 placed today", log_text)

                code, flat_text, err = run(ticket, ["flatten", "--symbol", "RELIANCE.NS",
                                                    "--now", "2026-10-19 15:15"])
                self.assertEqual(code, 0, err)
                self.assertIn("SELL 38 shares of RELIANCE.NS, market order, good for today (flat by 15:15 IST)",
                              flat_text)
                self.assertIn("Paper ticket mode only", flat_text)
                self.assertNotIn("Alpaca holds these shares", flat_text)

                # Flatten ticket keeps market=in and passes risk after 15:00 cutoff as an exit
                with open(os.path.join("trader", "orders.json"), encoding="utf-8") as fh:
                    flat_doc = json.load(fh)
                self.assertEqual(flat_doc["market"], "in")
                self.assertEqual(flat_doc["orders"][0]["qty"], "38")
                self.assertEqual(run(risk, ["--now", "2026-10-19 15:15"])[0], 0)
                self.assertEqual(orders_doc["market"], "in")
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
