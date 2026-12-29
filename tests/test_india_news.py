import datetime
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _load import load

news = load("trader-news", "news")


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = news.main(args)
    return code, out.getvalue(), err.getvalue()


GOOGLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Google News</title>
  <item>
    <title>Reliance Industries Q3 profit rises after Jio tariff move - Mint</title>
    <link>https://example.com/ril-q3</link>
    <guid>g1</guid>
    <pubDate>Thu, 24 Dec 2026 04:30:00 GMT</pubDate>
    <source url="https://www.livemint.com">Mint</source>
    <description>&lt;a href="https://example.com"&gt;Strong EBITDA margin&lt;/a&gt; beat estimates.</description>
  </item>
  <item>
    <title>SEBI issues compliance notice amid NSE order probe - Economic Times</title>
    <link>https://example.com/sebi-note</link>
    <guid>g2</guid>
    <pubDate>Thu, 24 Dec 2026 03:15:00 GMT</pubDate>
    <source url="https://economictimes.indiatimes.com">Economic Times</source>
    <description>Update for NSE:RELIANCE and RBI rate watchers.</description>
  </item>
</channel></rss>"""

CHART_RIL = json.dumps({
    "chart": {
        "result": [{
            "meta": {
                "symbol": "RELIANCE.NS",
                "regularMarketPrice": 1340.0,
                "chartPreviousClose": 1290.0,
                "regularMarketTime": 1798086600,  # 2026-12-24 04:30:00 UTC -> 10:00 IST
            }
        }]
    }
}).encode("utf-8")


class IndiaSymbolsAndFeeds(unittest.TestCase):
    def test_symbol_preservation(self):
        self.assertEqual(news.yahoo_symbol("RELIANCE.NS"), "RELIANCE.NS")
        self.assertEqual(news.yahoo_symbol("TCS.BO"), "TCS.BO")
        self.assertEqual(news.yahoo_symbol("BAJAJ-AUTO.NS"), "BAJAJ-AUTO.NS")
        self.assertEqual(news.yahoo_symbol("M&M.NS"), "M&M.NS")
        self.assertEqual(news.yahoo_symbol("^NSEI"), "^NSEI")
        self.assertEqual(news.yahoo_symbol("BRK.B"), "BRK-B")

    def test_india_feed_specs_encode_ampersand(self):
        specs = news.india_feed_specs("M&M.NS", "Mahindra & Mahindra Limited")
        self.assertEqual(len(specs), 3)
        self.assertTrue(any("region=IN&lang=en-IN" in url for _, url, _ in specs))
        self.assertTrue(any("M%26M.NS" in url for _, url, _ in specs))
        self.assertTrue(any("gl=IN" in url for _, url, _ in specs))

    def test_parse_google_rss_strips_publisher_and_html(self):
        items = news.parse_rss(GOOGLE_RSS, "RELIANCE.NS", source="Google News India")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["source"], "Mint")
        self.assertEqual(items[0]["title"], "Reliance Industries Q3 profit rises after Jio tariff move")
        self.assertEqual(items[0]["summary"], "Strong EBITDA margin beat estimates.")

    def test_india_tags_and_mentions(self):
        items = news.parse_rss(GOOGLE_RSS, "RELIANCE.NS", source="Google News India")
        news.tag(items, {"RELIANCE.NS": "Reliance Industries"}, market="in")
        self.assertIn("earnings", items[0]["tags"])
        self.assertIn("sebi_reg", items[1]["tags"])
        self.assertIn("rbi_macro", items[1]["tags"])
        self.assertIn("orders", items[1]["tags"])
        self.assertIn("risk", items[1]["tags"])
        self.assertEqual(items[1]["touches"], ["RELIANCE.NS"])


class IndiaCli(unittest.TestCase):
    def test_india_default_cli_ist_inr_no_sec_nag(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "google-in-RELIANCE.NS.xml"), "wb") as fh:
                fh.write(GOOGLE_RSS)
            with open(os.path.join(tmp, "chart-RELIANCE.NS.json"), "wb") as fh:
                fh.write(CHART_RIL)
            state = os.path.join(tmp, "state", "news.json")
            code, out, err = run([
                "--tickers", "RELIANCE.NS",
                "--offline", tmp,
                "--state", state,
                "--now", "2026-12-24 10:30",
                "--hours", "12",
                "--portfolio", os.path.join(tmp, "none.json"),
                "--watchlist", os.path.join(tmp, "none.json"),
                "--plan", os.path.join(tmp, "none.json"),
            ])
            self.assertEqual(code, 0, err)
            self.assertIn("IST", out)
            self.assertIn("₹1,340.00", out)
            self.assertIn("MOVING", out)
            self.assertIn("Mint", out)
            self.assertNotIn("SEC filings skipped", out)
            self.assertIn("Checked 2026-12-24 10:30 IST", out)

            # Second run should report nothing new
            code2, out2, _ = run([
                "--tickers", "RELIANCE.NS",
                "--offline", tmp,
                "--state", state,
                "--now", "2026-12-24 10:30",
                "--hours", "12",
                "--portfolio", os.path.join(tmp, "none.json"),
                "--watchlist", os.path.join(tmp, "none.json"),
                "--plan", os.path.join(tmp, "none.json"),
            ])
            self.assertEqual(code2, 1)
            self.assertIn("Nothing new.", out2)

    def test_india_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "google-in-RELIANCE.NS.xml"), "wb") as fh:
                fh.write(GOOGLE_RSS)
            state = os.path.join(tmp, "state.json")
            code, out, err = run([
                "--tickers", "RELIANCE.NS",
                "--offline", tmp,
                "--state", state,
                "--now", "2026-12-24 10:30",
                "--no-moves",
                "--json",
                "--dry-run",
                "--portfolio", os.path.join(tmp, "none.json"),
                "--watchlist", os.path.join(tmp, "none.json"),
                "--plan", os.path.join(tmp, "none.json"),
            ])
            self.assertEqual(code, 0, err)
            doc = json.loads(out)
            self.assertEqual(doc["market"], "in")
            self.assertEqual(len(doc["items"]), 2)
            self.assertFalse(os.path.exists(state))

    def test_ist_conversion_fixed_offset(self):
        utc = datetime.datetime(2026, 12, 24, 4, 30, tzinfo=datetime.timezone.utc)
        self.assertEqual(news.to_ist(utc).strftime("%Y-%m-%d %H:%M"), "2026-12-24 10:00")

    def test_india_noise_filter(self):
        self.assertTrue(news.is_india_noise(
            {"title": "India may achieve self-reliance before 2047", "summary": ""}, "RELIANCE.NS"))
        self.assertFalse(news.is_india_noise(
            {"title": "Reliance Industries Q3 profit rises", "summary": ""}, "RELIANCE.NS"))
        self.assertTrue(news.is_india_noise(
            {"title": "Income Tax Deadlines: TDS, TCS Deposits", "summary": ""}, "TCS.NS"))
        self.assertTrue(news.is_india_noise(
            {"title": "Tecsys (TSX:TCS) Stock Fair Value", "summary": ""}, "TCS.NS"))
        self.assertTrue(news.is_india_noise(
            {"title": "INFY270416C00012000 interactive stock chart", "summary": ""}, "INFY.NS"))
        self.assertTrue(news.is_india_noise(
            {"title": "RPOWER Share Price Today - Reliance Power on NSE/BSE", "summary": ""}, "RELIANCE.NS"))


if __name__ == "__main__":
    unittest.main()
