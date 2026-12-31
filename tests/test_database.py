"""Regression checks against the original CSV/Pandas dashboard calculations."""
import sqlite3
import tempfile
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal

from database import (
    DATA_DIR, ROOT, TABLES, campaign_catalog, ensure_database,
    load_dashboard, read_connection,
)


def read_csv(name):
    return pd.read_csv(DATA_DIR / f"MarketEdge_{name}.csv")


def original_scope(c, e, p, channels, names, start, end):
    filtered = c[c.Channel_Used.isin(channels) & c.Date.between(start, end)]
    if names:
        filtered = filtered[filtered.Campaign_Name.isin(names)]
    contacts = e[e.Campaign_ID.isin(filtered.Campaign_ID)]
    purchases = p[p.Contact_ID.isin(contacts.Contact_ID) & p.Purchase_Status.eq("Completed")]
    return filtered, contacts, purchases


def original_summary(e, key):
    g = e.groupby(key).agg(
        Sent=("Messages_Sent", "sum"), Delivered=("Delivered", "sum"),
        Clicks=("Clicked", "sum"), Conversions=("Converted", "sum"),
    ).reset_index()
    g["Conversion rate"] = g.Conversions / g.Delivered.replace(0, float("nan"))
    return g


class DatabaseRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.db = ensure_database(database_dir=cls.temp.name)
        c, u, e, p = (read_csv(name) for name in ("Campaigns", "Customers", "ContactEvents", "Purchases"))
        c["Date"] = pd.to_datetime(c.Date)
        e["Contact_Date"] = pd.to_datetime(e.Contact_Date)
        p["Purchase_Date"] = pd.to_datetime(p.Purchase_Date)
        e = e.merge(u[["Customer_ID", "Customer_Segment", "Prior_Engagement_Score", "Prior_Purchase_Frequency"]],
                    on="Customer_ID", validate="many_to_one").merge(
                        c[["Campaign_ID", "Campaign_Name"]], on="Campaign_ID", validate="many_to_one")
        cls.c, cls.e, cls.p = c, e, p
        cls.channels = tuple(sorted(c.Channel_Used.unique()))
        cls.start = c.Date.min().date().isoformat()
        cls.end = c.Date.max().date().isoformat()

    def compare_frame(self, actual, expected):
        assert_frame_equal(
            actual.reset_index(drop=True), expected.reset_index(drop=True),
            check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-7,
        )

    def test_schema_and_snapshot(self):
        self.assertEqual(ensure_database(database_dir=self.temp.name), self.db)
        self.compare_frame(campaign_catalog(self.db), self.c)
        with read_connection(self.db) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            for table in TABLES:
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0],
                                 len(read_csv(table)))
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM Campaigns")

    def assert_scope(self, channels, names, start, end):
        c, e, p = original_scope(self.c, self.e, self.p, channels, names, start, end)
        actual_c, actual_e, actual_p, results = load_dashboard(self.db, channels, names, start, end)
        self.compare_frame(actual_c, c)
        self.compare_frame(actual_e, e)
        self.compare_frame(actual_p, p)
        totals = results["executive"]
        self.assertAlmostEqual(totals["spend"], c.Campaign_Spend.sum(), places=6)
        self.assertAlmostEqual(totals["revenue"], p.Revenue.sum(), places=6)
        for field in ("Messages_Sent", "Delivered", "Opened", "Clicked", "Lead_Generated", "Converted"):
            self.assertEqual(totals[field], e[field].sum())
        self.assertEqual(totals["unique_converted"], e.loc[e.Converted.eq(1), "Customer_ID"].nunique())
        self.assertAlmostEqual(totals["conversion_rate"], e.Converted.sum() / e.Delivered.sum())
        self.assertAlmostEqual(totals["cost_per_conversion"], c.Campaign_Spend.sum() / e.Converted.sum())
        self.assertAlmostEqual(totals["roi"], (p.Revenue.sum() - c.Campaign_Spend.sum()) / c.Campaign_Spend.sum())

        expected_channel = original_summary(e, "Channel_Used").merge(
            c.groupby("Channel_Used").Campaign_Spend.sum().rename("Spend"), on="Channel_Used")
        expected_channel["Cost per conversion"] = expected_channel.Spend / expected_channel.Conversions.replace(0, float("nan"))
        expected_channel["CTR"] = expected_channel.Clicks / expected_channel.Delivered.replace(0, float("nan"))
        self.compare_frame(results["channel"], expected_channel)

        expected_campaign = original_summary(e, "Campaign_Name").merge(
            c[["Campaign_Name", "Campaign_Spend"]], on="Campaign_Name")
        expected_campaign["Cost per conversion"] = expected_campaign.Campaign_Spend / expected_campaign.Conversions.replace(0, float("nan"))
        self.compare_frame(results["campaign"], expected_campaign)
        self.compare_frame(results["segment"], original_summary(e, "Customer_Segment"))

        spend = c.assign(Month=c.Date.dt.to_period("M").astype(str)).groupby("Month").Campaign_Spend.sum().rename("Spend").to_frame()
        revenue = p.assign(Month=p.Purchase_Date.dt.to_period("M").astype(str)).groupby("Month").Revenue.sum()
        monthly = spend.join(revenue, how="outer").fillna(0).sort_index().reset_index()
        self.compare_frame(results["monthly"], monthly)

    def test_full_dataset_and_all_kpis(self):
        self.assert_scope(self.channels, (), self.start, self.end)

    def test_channel_date_filters(self):
        self.assert_scope(self.channels[:2], (), "2024-06-01", "2025-02-28")

    def test_campaign_filter_and_inclusive_date(self):
        selected = self.c.iloc[0]
        date = selected.Date.date().isoformat()
        self.assert_scope((selected.Channel_Used,), (selected.Campaign_Name,), date, date)

    def test_no_results_and_parameter_binding(self):
        for channels, names in [((), ()), (self.channels, ("' OR 1=1 --",))]:
            c, e, p, result = load_dashboard(self.db, channels, names, self.start, self.end)
            self.assertTrue(c.empty and e.empty and p.empty)
            self.assertEqual(result["executive"]["spend"], 0)
            self.assertIsNone(result["executive"]["conversion_rate"])
            self.assertTrue(result["channel"].empty and result["monthly"].empty)

    def test_standalone_ranked_analysis(self):
        with read_connection(self.db) as conn:
            ranked = pd.read_sql_query((ROOT / "sql" / "analysis_examples.sql").read_text(), conn)
        self.assertEqual(len(ranked), len(self.c))
        self.assertAlmostEqual(ranked.Campaign_Spend.sum(), self.c.Campaign_Spend.sum(), places=6)
        self.assertAlmostEqual(ranked.revenue.sum(), self.p.Revenue.sum(), places=6)
        self.assertEqual(ranked.conversions.sum(), self.e.Converted.sum())
        self.assertTrue((ranked.groupby("Channel_Used").channel_conversion_rank.min() == 1).all())


if __name__ == "__main__":
    unittest.main()
