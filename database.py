"""Build the bundled SQLite database and query it for the Streamlit dashboard."""

import csv
import hashlib
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SCHEMA = ROOT / "sql" / "schema.sql"
DATABASE_DIR = ROOT / ".marketedge"
# Import parent tables before their foreign-key dependents.
TABLES = ("Channels", "Customers", "Campaigns", "ContactEvents", "Purchases")
GROUP_KEYS = ("Channel_Used", "Customer_Segment", "Campaign_Name")


def _csv_path(table, data_dir):
    return Path(data_dir) / f"MarketEdge_{table}.csv"


def dataset_signature(data_dir=DATA_DIR):
    """Identify the schema + source snapshot by their bytes, not timestamps."""
    digest = hashlib.sha256()
    for path in (SCHEMA, *(_csv_path(t, data_dir) for t in TABLES)):
        digest.update(path.name.encode("utf-8"))
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _import_table(conn, table, data_dir):
    columns = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    names = [column[1] for column in columns]
    converters = {"TEXT": str, "INTEGER": int, "REAL": float}
    casts = [converters[column[2]] for column in columns]
    placeholders = ", ".join("?" for _ in names)
    identifiers = ", ".join(f'"{name}"' for name in names)
    with _csv_path(table, data_dir).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        if next(reader, None) != names:
            raise ValueError(f"{table}: CSV header does not match the SQL schema")

        def rows():
            for line, row in enumerate(reader, start=2):
                if len(row) != len(names) or any(value == "" for value in row):
                    raise ValueError(f"{table}: missing or malformed values at row {line}")
                yield tuple(cast(value) for cast, value in zip(casts, row))

        conn.executemany(
            f'INSERT INTO "{table}" ({identifiers}) VALUES ({placeholders})', rows()
        )


def ensure_database(data_dir=DATA_DIR, database_dir=DATABASE_DIR):
    """Build once per source/schema snapshot; never publish a partial DB."""
    signature = dataset_signature(data_dir)
    directory = Path(database_dir)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"marketedge-{signature}.sqlite3"
    if destination.is_file():
        return destination

    # Build next to the destination so atomic replace works across platforms.
    fd, temporary_name = tempfile.mkstemp(suffix=".sqlite3", dir=directory)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with closing(sqlite3.connect(temporary)) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(SCHEMA.read_text(encoding="utf-8"))
            for table in TABLES:
                _import_table(conn, table, data_dir)
            problems = conn.execute("PRAGMA foreign_key_check").fetchall()
            if problems:
                raise ValueError(f"Foreign-key violations: {problems[:5]}")
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("SQLite integrity check failed")
        # The connection is closed before the rename, including on Windows.
        os.replace(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def read_connection(database_path):
    """Open a read-only main database; filter tables are connection-local."""
    conn = sqlite3.connect(Path(database_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
    finally:
        conn.close()


def campaign_catalog(database_path):
    """Unfiltered dimension used to populate the dashboard's existing controls."""
    with read_connection(database_path) as conn:
        return pd.read_sql_query(
            "SELECT * FROM Campaigns ORDER BY Campaign_ID", conn, parse_dates=["Date"]
        )


def _scope(conn, channels, names, start, end):
    """Select campaign-start cohorts using bound parameters, not string values."""
    conditions = ["Date BETWEEN ? AND ?"]
    params = [start, end]
    for field, values in (("Channel_Used", channels), ("Campaign_Name", names)):
        if values:
            conditions.append(f'{field} IN ({",".join("?" for _ in values)})')
            params.extend(values)
        elif field == "Channel_Used":
            conditions.append("0")  # No selected channels means no records.
    conn.execute("CREATE TEMP TABLE SelectedCampaigns (Campaign_ID TEXT PRIMARY KEY)")
    conn.execute(
        "INSERT INTO SelectedCampaigns SELECT Campaign_ID FROM Campaigns WHERE "
        + " AND ".join(conditions),
        params,
    )
    conn.executescript("""
        CREATE TEMP VIEW ScopedCampaigns AS
        SELECT c.* FROM Campaigns c
        JOIN SelectedCampaigns s ON s.Campaign_ID = c.Campaign_ID;

        CREATE TEMP VIEW ScopedContacts AS
        SELECT e.* FROM ContactDetails e
        JOIN SelectedCampaigns s ON s.Campaign_ID = e.Campaign_ID;

        CREATE TEMP VIEW ScopedPurchases AS
        SELECT p.* FROM Purchases p
        JOIN ScopedContacts e ON e.Contact_ID = p.Contact_ID
        WHERE p.Purchase_Status = 'Completed';
    """)


def _summary(conn, key):
    # Only these fixed identifiers may be interpolated; UI values are bound.
    if key not in GROUP_KEYS:
        raise ValueError(f"Unsupported grouping: {key}")
    return pd.read_sql_query(f"""
        SELECT {key}, SUM(Messages_Sent) AS Sent, SUM(Delivered) AS Delivered,
               SUM(Clicked) AS Clicks, SUM(Converted) AS Conversions,
               1.0 * SUM(Converted) / NULLIF(SUM(Delivered), 0) AS "Conversion rate"
        FROM ScopedContacts
        GROUP BY {key}
        ORDER BY {key}
    """, conn)


# Independent campaign, contact and purchase aggregates prevent spend fan-out.
EXECUTIVE_SQL = """
WITH campaign_totals AS (
    SELECT COALESCE(SUM(Campaign_Spend), 0) AS spend FROM ScopedCampaigns
), contact_totals AS (
    SELECT COALESCE(SUM(Messages_Sent), 0) AS Messages_Sent,
           COALESCE(SUM(Delivered), 0) AS Delivered,
           COALESCE(SUM(Opened), 0) AS Opened,
           COALESCE(SUM(Clicked), 0) AS Clicked,
           COALESCE(SUM(Lead_Generated), 0) AS Lead_Generated,
           COALESCE(SUM(Converted), 0) AS Converted,
           COUNT(DISTINCT CASE WHEN Converted = 1 THEN Customer_ID END) AS unique_converted
    FROM ScopedContacts
), purchase_totals AS (
    SELECT COALESCE(SUM(Revenue), 0) AS revenue FROM ScopedPurchases
)
SELECT c.*, t.*, p.*,
       1.0 * t.Converted / NULLIF(t.Delivered, 0) AS conversion_rate,
       c.spend / NULLIF(t.Converted, 0) AS cost_per_conversion,
       (p.revenue - c.spend) / NULLIF(c.spend, 0) AS roi
FROM campaign_totals c CROSS JOIN contact_totals t CROSS JOIN purchase_totals p
"""

CHANNEL_SQL = """
WITH response AS (
    SELECT Channel_Used, SUM(Messages_Sent) AS Sent, SUM(Delivered) AS Delivered,
           SUM(Clicked) AS Clicks, SUM(Converted) AS Conversions
    FROM ScopedContacts GROUP BY Channel_Used
), spend AS (
    SELECT Channel_Used, SUM(Campaign_Spend) AS Spend
    FROM ScopedCampaigns GROUP BY Channel_Used
)
SELECT r.*, 1.0 * r.Conversions / NULLIF(r.Delivered, 0) AS "Conversion rate",
       s.Spend, s.Spend / NULLIF(r.Conversions, 0) AS "Cost per conversion",
       1.0 * r.Clicks / NULLIF(r.Delivered, 0) AS CTR
FROM response r JOIN spend s ON s.Channel_Used = r.Channel_Used
ORDER BY r.Channel_Used
"""

CAMPAIGN_SQL = """
WITH response AS (
    SELECT Campaign_Name, SUM(Messages_Sent) AS Sent, SUM(Delivered) AS Delivered,
           SUM(Clicked) AS Clicks, SUM(Converted) AS Conversions
    FROM ScopedContacts GROUP BY Campaign_Name
)
SELECT r.*, 1.0 * r.Conversions / NULLIF(r.Delivered, 0) AS "Conversion rate",
       c.Campaign_Spend, c.Campaign_Spend / NULLIF(r.Conversions, 0) AS "Cost per conversion"
FROM response r JOIN ScopedCampaigns c ON c.Campaign_Name = r.Campaign_Name
ORDER BY r.Campaign_Name, c.Campaign_ID
"""

MONTHLY_SQL = """
WITH spend AS (
    SELECT substr(Date, 1, 7) AS Month, SUM(Campaign_Spend) AS Spend
    FROM ScopedCampaigns GROUP BY substr(Date, 1, 7)
), revenue AS (
    SELECT substr(Purchase_Date, 1, 7) AS Month, SUM(Revenue) AS Revenue
    FROM ScopedPurchases GROUP BY substr(Purchase_Date, 1, 7)
), months AS (
    SELECT Month FROM spend UNION SELECT Month FROM revenue
)
SELECT m.Month, COALESCE(s.Spend, 0) AS Spend, COALESCE(r.Revenue, 0) AS Revenue
FROM months m
LEFT JOIN spend s ON s.Month = m.Month
LEFT JOIN revenue r ON r.Month = m.Month
ORDER BY m.Month
"""


def load_dashboard(database_path, channels, names, start, end):
    """Run the real filtered SQL queries and return DataFrames for Plotly/SciPy."""
    with read_connection(database_path) as conn:
        _scope(conn, channels, names, start, end)
        campaigns = pd.read_sql_query(
            "SELECT * FROM ScopedCampaigns ORDER BY Campaign_ID", conn, parse_dates=["Date"]
        )
        contacts = pd.read_sql_query(
            "SELECT * FROM ScopedContacts ORDER BY Contact_ID", conn, parse_dates=["Contact_Date"]
        )
        purchases = pd.read_sql_query(
            "SELECT * FROM ScopedPurchases ORDER BY Purchase_ID", conn, parse_dates=["Purchase_Date"]
        )
        conn.row_factory = sqlite3.Row
        executive = dict(conn.execute(EXECUTIVE_SQL).fetchone())
        conn.row_factory = None
        # Ratios may be NULL for zero denominators; pandas/Plotly represent them as NaN.
        # Force float dtype even when every row of a ratio column is NULL.
        channel = pd.read_sql_query(CHANNEL_SQL, conn).astype({
            "Conversion rate": float, "Cost per conversion": float, "CTR": float
        })
        campaign = pd.read_sql_query(CAMPAIGN_SQL, conn).astype({
            "Conversion rate": float, "Cost per conversion": float
        })
        segment = _summary(conn, "Customer_Segment").astype({"Conversion rate": float})
        monthly = pd.read_sql_query(MONTHLY_SQL, conn)
        return campaigns, contacts, purchases, {
            "executive": executive, "channel": channel, "campaign": campaign,
            "segment": segment, "monthly": monthly,
        }


if __name__ == "__main__":
    path = ensure_database()
    print(f"SQLite database: {path}")
    with read_connection(path) as connection:
        for table in TABLES:
            count = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            print(f"{table}: {count:,} rows")
