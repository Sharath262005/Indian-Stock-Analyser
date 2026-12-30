import datetime
import importlib.util
import os
import sys
import unittest

from _load import ROOT


def load_app():
    path = os.path.join(ROOT, "app.py")
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("indian_stock_app", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev


app = load_app()


class IndiaAppHolidayCalendar(unittest.TestCase):
    def test_regular_weekday_open_and_after_close(self):
        open_dt = datetime.datetime(2026, 10, 19, 10, 30, tzinfo=app.IST)
        st_open = app.ist_market_status(open_dt)
        self.assertTrue(st_open["open"])
        self.assertIsNone(st_open["holiday"])
        self.assertTrue(st_open["calendar_known"])
        self.assertEqual(st_open["reason"], "Regular NSE/BSE session")

        closed_dt = datetime.datetime(2026, 10, 19, 15, 30, tzinfo=app.IST)
        st_closed = app.ist_market_status(closed_dt)
        self.assertFalse(st_closed["open"])
        self.assertEqual(st_closed["reason"], "After 15:30 IST close")

    def test_weekend_and_nse_holidays_closed(self):
        weekend = datetime.datetime(2026, 12, 27, 11, 0, tzinfo=app.IST)
        self.assertFalse(app.ist_market_status(weekend)["open"])
        self.assertEqual(app.ist_market_status(weekend)["reason"], "Weekend (NSE/BSE closed)")

        gandhi = datetime.datetime(2026, 10, 2, 11, 0, tzinfo=app.IST)
        st_g = app.ist_market_status(gandhi)
        self.assertFalse(st_g["open"])
        self.assertEqual(st_g["holiday"], "Mahatma Gandhi Jayanti")
        self.assertIn("Mahatma Gandhi Jayanti", st_g["reason"])

        dussehra = datetime.datetime(2026, 10, 20, 10, 0, tzinfo=app.IST)
        st_d = app.ist_market_status(dussehra)
        self.assertFalse(st_d["open"])
        self.assertEqual(st_d["holiday"], "Dussehra")

        diwali_2027 = datetime.datetime(2027, 10, 29, 10, 0, tzinfo=app.IST)
        st_diw = app.ist_market_status(diwali_2027)
        self.assertFalse(st_diw["open"])
        self.assertIn("Diwali Laxmi Pujan", st_diw["holiday"])

    def test_calendar_known_false_outside_2026_2027(self):
        future_dt = datetime.datetime(2028, 1, 26, 11, 0, tzinfo=app.IST)
        st = app.ist_market_status(future_dt)
        self.assertFalse(st["calendar_known"])
        self.assertIsNone(st["holiday"])

    def test_next_trading_dates_skips_weekends_and_holidays(self):
        dates = app._next_trading_dates(datetime.date(2026, 10, 16), 3)
        # 2026-10-17/18 weekend, 2026-10-19 Mon, 2026-10-20 Tue (Dussehra), 2026-10-21 Wed, 2026-10-22 Thu
        self.assertEqual(dates, ["2026-10-19", "2026-10-21", "2026-10-22"])


class IndiaAppVercelSupport(unittest.TestCase):
    def test_vercel_env_uses_tmp_sqlite_path(self):
        old_vercel = os.environ.get("VERCEL")
        old_db = os.environ.pop("DB_PATH", None)
        old_data = os.environ.pop("DATA_DIR", None)
        try:
            os.environ["VERCEL"] = "1"
            self.assertEqual(str(app._resolve_db_path()).replace("\\", "/"), "/tmp/analyser.db")
        finally:
            if old_vercel is None:
                os.environ.pop("VERCEL", None)
            else:
                os.environ["VERCEL"] = old_vercel
            if old_db is not None:
                os.environ["DB_PATH"] = old_db
            if old_data is not None:
                os.environ["DATA_DIR"] = old_data

    def test_normalize_vercel_path_restores_route_and_query(self):
        path = os.path.join(ROOT, "api", "index.py")
        prev = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location("vercel_api_index", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = prev
        self.assertEqual(mod.normalize_vercel_path("/api/index?__vercel_path=/"), "/")
        self.assertEqual(
            mod.normalize_vercel_path("/api/index?__vercel_path=/api/india/stock&symbol=RELIANCE.NS&horizon=15d"),
            "/api/india/stock?symbol=RELIANCE.NS&horizon=15d",
        )
        self.assertEqual(
            mod.normalize_vercel_path("/api/india/status?probe=1"),
            "/api/india/status?probe=1",
        )


if __name__ == "__main__":
    unittest.main()
