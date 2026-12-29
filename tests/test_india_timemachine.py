import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import load

tm = load("trader-timemachine", "timemachine")
exitp = load("trader-exit", "exit")
entry = load("trader-entry", "entry")
DT = datetime.datetime
D = datetime.date


def run(mod, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = mod.main(argv)
    return code, out.getvalue(), err.getvalue()


def ts_ist(day_str, hhmm):
    utc = tm.ist_to_utc(DT.strptime(day_str + " " + hhmm, "%Y-%m-%d %H:%M"))
    return int((utc - DT(1970, 1, 1)).total_seconds())


def make_india_60d_chart(symbol="RELIANCE.NS", n_sessions=25, entry_day="2026-10-19",
                         short_session_bars=70, include_outside=False):
    # Generate n_sessions full 75-bar NSE weekdays strictly before entry_day, plus 1 short session,
    # plus entry_day opening bars (09:15..09:40 IST) where bar 3 (09:30, closing 09:35) triggers at 1305.
    days = []
    d = D.fromisoformat(entry_day) - datetime.timedelta(days=1)
    while len(days) < n_sessions + (1 if short_session_bars else 0):
        if d.weekday() < 5:
            days.append(d.isoformat())
        d -= datetime.timedelta(days=1)
    days.reverse()

    stamps, opens, highs, lows, closes, vols = [], [], [], [], [], []
    base = 1295.0
    for idx, day_str in enumerate(days):
        count = short_session_bars if (short_session_bars and idx == 0) else 75
        t0 = DT.strptime(day_str + " 09:15", "%Y-%m-%d %H:%M")
        p = base + (idx % 5) * 1.5
        for slot in range(count):
            t = t0 + datetime.timedelta(minutes=5 * slot)
            drift = 1.8 if (slot == 3 and idx % 2 == 0) else (-0.7 if slot % 4 == 0 else 0.5)
            o = round(p, 2)
            c = round(p + drift, 2)
            h = round(max(o, c) + 2.2, 2)
            lo = round(min(o, c) - 2.0, 2)
            stamps.append(ts_ist(day_str, t.strftime("%H:%M")))
            opens.append(o)
            highs.append(h)
            lows.append(lo)
            closes.append(c)
            vols.append(12000 + slot * 100)
            p = c

    if include_outside:
        for hhmm in ("09:10", "15:30"):
            stamps.append(ts_ist(entry_day, hhmm))
            opens.append(1290.0)
            highs.append(1291.0)
            lows.append(1289.0)
            closes.append(1290.0)
            vols.append(1000)

    # Entry day: 09:15..09:35 (OR high = 1301, OR low = 1292, bar 3 closes 1305 -> triggers 09:35 AM IST)
    entry_bars = [
        ("09:15", 1294.0, 1299.0, 1292.0, 1295.0, 10000),
        ("09:20", 1295.0, 1300.0, 1295.0, 1298.0, 12000),
        ("09:25", 1298.0, 1301.0, 1297.0, 1300.0, 11000),
        ("09:30", 1300.0, 1307.0, 1300.0, 1305.0, 15000),
        ("09:35", 1305.0, 1308.0, 1303.0, 1306.0, 13000),
    ]
    for hhmm, o, h, lo, c, v in entry_bars:
        stamps.append(ts_ist(entry_day, hhmm))
        opens.append(o)
        highs.append(h)
        lows.append(lo)
        closes.append(c)
        vols.append(v)

    # Sort by timestamp so outside_hours 09:10/15:30 stay ordered cleanly
    order = sorted(range(len(stamps)), key=lambda i: stamps[i])
    stamps = [stamps[i] for i in order]
    opens = [opens[i] for i in order]
    highs = [highs[i] for i in order]
    lows = [lows[i] for i in order]
    closes = [closes[i] for i in order]
    vols = [vols[i] for i in order]

    rmt = ts_ist(entry_day, "09:40")
    return {
        "chart": {
            "result": [{
                "meta": {"symbol": symbol, "regularMarketTime": rmt, "dataGranularity": "5m"},
                "timestamp": stamps,
                "indicators": {"quote": [{"open": opens, "high": highs, "low": lows, "close": closes, "volume": vols}]},
            }],
            "error": None,
        }
    }


INDIA_PLAN = {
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
    "target": 1313.5,
    "target_r": 1.0,
    "risk_per_share": 8.5,
    "flat_by": "15:15",
}


class IndiaSymbolsAndBars(unittest.TestCase):
    def test_indian_symbols_regex_and_url_encoding(self):
        for sym in ("RELIANCE.NS", "TCS.BO", "BAJAJ-AUTO.NS", "M&M.NS", "ICICIBANK.NS", "TATAMOTORS.NS", "^NSEI"):
            p = tm.normalize_plan(dict(INDIA_PLAN, symbol=sym), market="in")
            self.assertEqual(p["symbol"], sym)
            self.assertEqual(p["market"], "in")
        self.assertIn("/M%26M.NS?", tm.chart_url("M&M.NS"))
        self.assertIn("/BRK-B?", tm.chart_url("BRK.B"))

    def test_75_bar_session_parsing_and_short_session_excluded(self):
        text = json.dumps(make_india_60d_chart(n_sessions=25, short_session_bars=70, include_outside=True))
        plan = tm.normalize_plan(INDIA_PLAN, market="in")
        now_utc = tm.parse_now("2026-10-19 09:40 IST", market="in")
        doc = tm.time_machine(text, plan, now_utc, replays=400, seed=19, market="in")
        self.assertEqual(doc["market"], "in")
        self.assertEqual(doc["data"]["dropped"]["outside_hours"], 2)
        self.assertEqual(doc["mc"]["pool_sessions"], 25)
        self.assertEqual(len(doc["data"]["short_sessions_left_out"]), 1)
        self.assertEqual(doc["data"]["short_sessions_left_out"][0]["bars"], 70)
        self.assertEqual(doc["mc"]["until"], "15:30")
        self.assertEqual(doc["mc"]["bars_left"], 71)
        self.assertEqual((doc["mc"]["band_times"][0], doc["mc"]["band_times"][-1]), ("09:35", "15:30"))
        self.assertTrue(doc["data"]["last_bar"].endswith("IST"))

    def test_india_entry_bounds_and_until_1515(self):
        self.assertEqual(tm.normalize_plan(dict(INDIA_PLAN, entry_time="9:20 AM", entry_bar=None), market="in")["entry_bar"], 0)
        self.assertEqual(tm.normalize_plan(dict(INDIA_PLAN, entry_time="3:25 PM", entry_bar=None), market="in")["entry_bar"], 73)
        with self.assertRaises(tm.TMError):
            tm.normalize_plan(dict(INDIA_PLAN, entry_time="3:30 PM", entry_bar=None), market="in")
        with self.assertRaises(tm.TMError):
            tm.normalize_plan(dict(INDIA_PLAN, opening_range={"minutes": 375}), market="in")
        text = json.dumps(make_india_60d_chart(n_sessions=22, short_session_bars=0))
        plan = tm.normalize_plan(INDIA_PLAN, market="in")
        now_utc = tm.parse_now("2026-10-19 09:40", market="in")
        doc = tm.time_machine(text, plan, now_utc, replays=300, until="15:15", market="in")
        self.assertEqual((doc["mc"]["until"], doc["mc"]["bars_left"]), ("15:15", 68))
        with self.assertRaises(tm.TMError):
            tm.time_machine(text, plan, now_utc, replays=10, until="15:35", market="in")

    def test_73_74_bar_nse_sessions_accepted_without_fabricating(self):
        # Mirror real Yahoo Finance NSE output where most sessions omit slots [73, 74] (15:20-15:30 IST).
        doc = make_india_60d_chart(n_sessions=25, short_session_bars=70)
        r = doc["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        # Identify distinct past trading days (excluding 2026-10-19 and the 70-bar day).
        by_day = {}
        for i, ts in enumerate(r["timestamp"]):
            local = tm.to_ist(tm.utc_of(ts))
            d_str = local.date().isoformat()
            if d_str != "2026-10-19":
                by_day.setdefault(d_str, []).append((i, (local.hour * 60 + local.minute - tm.INDIA_OPEN_MIN) // 5))
        full_days = [d for d in sorted(by_day) if len(by_day[d]) == 75]
        drop_idx = set()
        for d in full_days[:15]:  # 15 sessions with 73 bars (drop slots 73, 74)
            drop_idx.update(i for i, slot in by_day[d] if slot in (73, 74))
        for d in full_days[15:23]:  # 8 sessions with 74 bars (drop slot 74)
            drop_idx.update(i for i, slot in by_day[d] if slot == 74)
        # Remaining 2 sessions stay at 75 bars.
        keep = [i for i in range(len(r["timestamp"])) if i not in drop_idx]
        r["timestamp"] = [r["timestamp"][i] for i in keep]
        for k in q:
            q[k] = [q[k][i] for i in keep]

        plan = tm.normalize_plan(INDIA_PLAN, market="in")
        now_utc = tm.parse_now("2026-10-19 09:40 IST", market="in")
        res_1515 = tm.time_machine(json.dumps(doc), plan, now_utc, replays=300, until="15:15", market="in")
        res_1530 = tm.time_machine(json.dumps(doc), plan, now_utc, replays=300, until="15:30", market="in")
        self.assertEqual(res_1515["mc"]["pool_sessions"], 25)
        self.assertEqual(res_1530["mc"]["pool_sessions"], 25)
        self.assertEqual(len(res_1515["data"]["short_sessions_left_out"]), 1)
        self.assertTrue(any("73-74 of 75 bars" in w and "not fabricated" in w for w in res_1515["warnings"]))

        _, bars, _ = tm.parse_bars(tm.chart_result(json.dumps(doc), "RELIANCE.NS"), now_utc, market="in")
        sessions, _ = tm.full_sessions(tm.split_sessions(bars), "2026-10-19", market="in")
        pool = tm.build_pool(sessions, market="in")
        self.assertEqual((len(pool[72]), len(pool[73]), len(pool[74])), (25, 10, 2))


class IndiaCliAndChain(unittest.TestCase):
    def test_offline_folder_m_and_m_and_report_formatting(self):
        with tempfile.TemporaryDirectory() as tmp:
            chart_file = os.path.join(tmp, "M&M.NS-60d5m.json")
            with open(chart_file, "w", encoding="utf-8") as fh:
                json.dump(make_india_60d_chart(symbol="M&M.NS", n_sessions=22, short_session_bars=0), fh)
            code, text, err = run(tm, ["run", "--symbol", "M&M.NS", "--date", "2026-10-19",
                                       "--entry", "1305", "--stop", "1296.50", "--target", "1313.50",
                                       "--entry-time", "9:35 AM", "--offline", tmp,
                                       "--now", "2026-10-19 09:40", "--replays", "300", "--seed", "19"])
            self.assertEqual(code, 0, err)
            self.assertIn("M&M.NS buy", text)
            self.assertIn("₹1,305.00", text)
            self.assertIn("9:35 AM IST", text)
            self.assertIn("3:30 PM IST", text)
            for forbidden in ("profit", "P&L", "guarantee", "real time", "tick by tick"):
                self.assertNotIn(forbidden, text)

    def test_same_seed_reproducible_and_short_pool_refused(self):
        plan = tm.normalize_plan(INDIA_PLAN, market="in")
        now_utc = tm.parse_now("2026-10-19 09:40", market="in")
        text22 = json.dumps(make_india_60d_chart(n_sessions=22, short_session_bars=0))
        a = tm.time_machine(text22, plan, now_utc, replays=500, seed=11, market="in")["mc"]
        b = tm.time_machine(text22, plan, now_utc, replays=500, seed=11, market="in")["mc"]
        self.assertEqual(a, b)
        text19 = json.dumps(make_india_60d_chart(n_sessions=19, short_session_bars=0))
        with self.assertRaises(tm.TMError) as cm:
            tm.time_machine(text19, plan, now_utc, replays=100, market="in")
        self.assertIn("only 19 full session(s)", str(cm.exception))

    def test_entry_exit_timemachine_chain_india(self):
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                os.mkdir("trader")
                chart_path = os.path.join(tmp, "RELIANCE.NS-60d5m.json")
                with open(chart_path, "w", encoding="utf-8") as fh:
                    json.dump(make_india_60d_chart(n_sessions=25, short_session_bars=0), fh)
                code, _, err = run(entry, ["check", "RELIANCE.NS", "--offline", chart_path,
                                           "--now", "2026-10-19 09:35", "--write"])
                self.assertEqual(code, 0, err)
                code, _, err = run(exitp, ["plan", "--stop", "or-mid", "--target", "1R",
                                           "--now", "2026-10-19 09:36", "--write"])
                self.assertEqual(code, 0, err)
                code, out_text, err = run(tm, ["run", "--offline", chart_path, "--until", "15:15",
                                               "--now", "2026-10-19 09:40", "--replays", "500", "--write"])
                self.assertEqual(code, 0, err)
                self.assertIn("₹1,305.00", out_text)
                self.assertIn("3:15 PM IST", out_text)
                with open(os.path.join("trader", "timemachine.json"), encoding="utf-8") as fh:
                    saved = json.load(fh)
                self.assertEqual(saved["market"], "in")
                self.assertEqual(saved["plan"]["market"], "in")
                self.assertEqual(saved["mc"]["until"], "15:15")
                self.assertEqual(saved["mc"]["pool_sessions"], 25)
                code, chart_text, err = run(tm, ["chart", "--from"])
                self.assertEqual(code, 0, err)
                self.assertIn("9:35 AM IST entry", chart_text)
                self.assertIn("* median", chart_text)
                self.assertIn("target", chart_text)
                self.assertIn("stop", chart_text)
                self.assertIn("entry", chart_text)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
