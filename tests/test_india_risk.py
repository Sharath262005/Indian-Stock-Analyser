import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from _load import load

check = load("trader-risk", "check")
ticket = load("trader-broker", "ticket")


def india_cfg(**over):
    c = {"market": "in", "budget": 100000, "paper": True}
    c.update(over)
    return c


def india_order(sym="RELIANCE.NS", qty="20", entry=1305.0, stop=1296.5, target=1322.0, **over):
    o = {
        "symbol": sym,
        "side": "buy",
        "qty": str(qty),
        "type": "market",
        "time_in_force": "day",
        "order_class": "bracket",
        "take_profit_limit_price": "%.2f" % target,
        "stop_loss_stop_price": "%.2f" % stop,
        "plan": {"entry": entry, "stop": stop, "target": target},
    }
    o.update(over)
    return o


class IndiaRiskChecks(unittest.TestCase):
    def test_nse_bse_symbols_accepted_and_bad_assets_blocked(self):
        now = check.parse_now("2026-10-19 09:35 IST", market="in")
        for sym in ("RELIANCE.NS", "TCS.BO", "HDFCBANK.NS", "BAJAJ-AUTO.NS", "M&M.NS", "TATAMOTORS.NS"):
            res = check.check([india_order(sym=sym)], india_cfg(), now=now, market="in")
            self.assertEqual(res["results"][0]["verdict"], "PASS", (sym, res["results"][0]["reasons"]))
        crypto = check.check([india_order(sym="BTC/USD")], india_cfg(), now=now, market="in")
        self.assertEqual(crypto["results"][0]["verdict"], "BLOCK")
        self.assertIn("NSE/BSE", " ".join(crypto["results"][0]["reasons"]))
        opt = check.check([india_order(sym="BE270617C00100000")], india_cfg(), now=now, market="in")
        self.assertEqual(opt["results"][0]["verdict"], "BLOCK")
        self.assertIn("option", " ".join(opt["results"][0]["reasons"]))

    def test_ist_window_and_nse_holidays(self):
        cases = [
            ("2026-10-19 09:10", "the market is closed"),
            ("2026-10-19 09:29", "no new entries before 09:30 IST"),
            ("2026-10-19 15:01", "no new entries after 15:00 IST"),
            ("2026-10-19 15:30", "the market is closed"),
            ("2026-10-02 10:00", "NSE holiday: Mahatma Gandhi Jayanti"),
            ("2026-10-20 10:00", "NSE holiday: Dussehra"),
            ("2027-10-29 10:00", "Diwali Laxmi Pujan"),
        ]
        for when, want in cases:
            res = check.check([india_order()], india_cfg(), now=check.parse_now(when, market="in"), market="in")
            self.assertEqual(res["results"][0]["verdict"], "BLOCK", when)
            self.assertIn(want, " ".join(res["results"][0]["reasons"]), when)
        for when in ("2026-10-19 09:30", "2026-10-19 15:00"):
            res = check.check([india_order()], india_cfg(), now=check.parse_now(when, market="in"), market="in")
            self.assertEqual(res["results"][0]["verdict"], "PASS", when)

    def test_inr_defaults_and_limits(self):
        now = check.parse_now("2026-10-19 09:35", market="in")
        # 20 shares * 8.50 risk = ₹170 (<= ₹1,000), value ₹26,100 (<= ₹50,000) -> PASS
        res = check.check([india_order(qty="20")], india_cfg(), now=now, market="in")
        r = res["results"][0]
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["value_inr"], 26100.0)
        self.assertIsNone(r["value_usd"])
        self.assertEqual(r["max_loss"], 170.0)
        # 40 shares -> value ₹52,200 (> ₹50,000 max order) -> BLOCK
        big = check.check([india_order(qty="40")], india_cfg(), now=now, market="in")
        self.assertIn("over your ₹50,000 max order", " ".join(big["results"][0]["reasons"]))
        # Wide stop: 10 shares * 120 risk = ₹1,200 (> ₹1,000 max loss) -> BLOCK
        loss = check.check([india_order(qty="10", entry=1305.0, stop=1185.0, target=1500.0)],
                           india_cfg(), now=now, market="in")
        self.assertIn("over your ₹1,000 max loss per trade", " ".join(loss["results"][0]["reasons"]))
        # Custom INR limit override
        custom = check.check([india_order(qty="20")], india_cfg(max_loss_per_trade_inr=100), now=now, market="in")
        self.assertIn("over your ₹100 max loss per trade", " ".join(custom["results"][0]["reasons"]))

    def test_pdt_guard_ignored_with_warning_in_india_mode(self):
        now = check.parse_now("2026-10-19 09:35", market="in")
        res = check.check([india_order()], india_cfg(pdt_guard=True), now=now, market="in")
        self.assertEqual(res["results"][0]["verdict"], "PASS")
        self.assertIsNone(res["today"]["day_trades_5d"])
        self.assertTrue(any("FINRA" in w for w in res["warnings"]))

    def test_cli_india_report_and_default_us_config_ignored(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.makedirs("trader")
                # Shipped-style US config should be ignored when running in India mode.
                with open(os.path.join("trader", "config.json"), "w", encoding="utf-8") as fh:
                    json.dump({"budget": 5000, "max_order_usd": 4000, "max_loss_per_trade_usd": 50,
                               "no_entries_before": "09:45", "no_entries_after": "15:30"}, fh)
                with open(os.path.join("trader", "orders.json"), "w", encoding="utf-8") as fh:
                    json.dump({"market": "in", "orders": [india_order(sym="RELIANCE.NS", qty="20")]}, fh)
                with open(os.path.join("trader", "portfolio.json"), "w", encoding="utf-8") as fh:
                    json.dump({"cash": 100000, "positions": []}, fh)
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = check.main(["--now", "2026-10-19 09:35", "--no-write"])
                text = buf.getvalue()
                self.assertEqual(code, 0, text)
                self.assertIn("PASS  #1 buy RELIANCE.NS 20 shares, entry", text)
                self.assertIn("max loss ₹170 (limit ₹1,000)", text)
                self.assertIn("1 passed, 0 blocked at 2026-10-19 09:35 IST", text)
                self.assertIn("₹73,900", text)
                self.assertEqual(check.fingerprint(india_order()), ticket.fingerprint(india_order()))
            finally:
                os.chdir(cwd)

    def test_exit_after_1500_ist_passes(self):
        pf = {"cash": 73900.0, "positions": [{"ticker": "RELIANCE.NS", "shares": 20,
                                               "lots": [{"date": "2026-10-19", "shares": 20, "cost": 26100.0}]}]}
        sell = {"symbol": "RELIANCE.NS", "side": "sell", "qty": "20", "type": "market", "time_in_force": "day"}
        res = check.check([sell], india_cfg(), portfolio=pf, now=check.parse_now("2026-10-19 15:15", market="in"),
                          market="in")
        self.assertEqual(res["results"][0]["verdict"], "PASS")
        self.assertEqual(res["results"][0]["kind"], "exit")


if __name__ == "__main__":
    unittest.main()
