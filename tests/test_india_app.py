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


if __name__ == "__main__":
    unittest.main()
