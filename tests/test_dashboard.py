"""Smoke-test each Streamlit page using the real database, without a browser."""
import unittest

from streamlit.testing.v1 import AppTest

from database import ROOT


class DashboardSmokeTest(unittest.TestCase):
    def test_all_pages_and_empty_filter(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertEqual(len(app.metric), 5)
        self.assertEqual(app.metric[0].label, "Campaign spend")
        self.assertEqual(app.metric[0].value, "₹8,059,160")
        self.assertEqual(app.metric[1].value, "₹22,644,866")
        self.assertEqual(app.metric[2].value, "190,910")
        self.assertEqual(app.metric[3].value, "8,188")
        self.assertEqual(app.metric[4].value, "4.29%")
        for page in (
            "Channel Performance", "Customer Segment Analysis", "Campaign Detail",
            "Statistical Comparison", "Data & Definitions", "Executive Campaign Overview",
        ):
            with self.subTest(page=page):
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception, str(app.exception))
        app.sidebar.multiselect[0].set_value([]).run()
        self.assertFalse(app.exception, str(app.exception))
        self.assertTrue(any("No matching campaigns" in w.value for w in app.warning))


if __name__ == "__main__":
    unittest.main()
