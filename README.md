# MarketEdge Marketing Intelligence

Interactive marketing campaign analytics using **SQLite, SQL, Python, Pandas, Streamlit, Plotly, SciPy and Statsmodels**. The supplied dataset is synthetic educational data; currency is INR.

## Run locally

Use Python 3.11 or 3.12 and Git. No database server, account, API key, password or paid service is needed. SQLite is included in Python.

From the repository directory:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows, use `py` instead of `python` if needed. The app automatically imports the five bundled CSVs into a local SQLite file on first launch. Allow a few seconds for the first build/query. A new database is generated automatically if the CSV or schema contents change.

To build and inspect the database separately:

```bash
python database.py
```

This prints the generated database path and row counts. The file is stored in the ignored `.marketedge/` folder. Open that file with the SQLite CLI (if installed) or any local SQLite database viewer. If you need to rebuild a corrupted/modified generated database, stop the app and remove the generated `.marketedge/` folder before relaunching. Keep the original files in `data/`.

## Architecture

```text
CSV source files -> SQLite import + relational schema
                 -> parameter-bound SQL filters, joins, CTEs, GROUP BY
                 -> Pandas DataFrames -> Streamlit + Plotly
                                      -> SciPy/Statsmodels for inference
```

| SQL table | Grain / primary key | Rows in bundled dataset |
| --- | --- | ---: |
| Channels | One marketing channel / Channel_ID | 6 |
| Customers | One customer / Customer_ID | 30,000 |
| Campaigns | One campaign / Campaign_ID | 60 |
| ContactEvents | One customer-campaign contact snapshot / Contact_ID | 200,000 |
| Purchases | One purchase / Purchase_ID | 8,188 |

The schema in [sql/schema.sql](sql/schema.sql) declares primary keys, foreign keys, the unique purchase-to-contact relationship, funnel-flag checks and indexes. The importer converts CSV values to their declared types, checks relations and database integrity, and publishes only a complete database. The app uses read-only connections and temporary, connection-local filter views.

## SQL in the live app

- [database.py](database.py): loads the campaign filter controls and uses bound SQL parameters for campaign selection; joins contacts to customers and campaigns in SQL; filters completed purchases by their linked contacts.
- SQL aggregates calculate message funnel totals, distinct converting customers, spend, revenue, conversion rate, cost per conversion, ROI, segmented and channel performance, campaign-level KPIs and monthly spend/revenue (CTEs, joins, groupings, and NULLIF for zero denominators).
- [sql/analysis_examples.sql](sql/analysis_examples.sql): an additional runnable query ranking campaigns within their channel using CTEs, OUTER/INNER JOINs, aggregations and DENSE_RANK. The ranking is a standalone analysis example, not a new dashboard page.

Open the generated database in a SQLite viewer and run the SQL file directly, or run this snippet in Python:

```python
import pandas as pd
from database import ensure_database, read_connection, ROOT

with read_connection(ensure_database()) as conn:
    ranked = pd.read_sql_query(
        (ROOT / "sql/analysis_examples.sql").read_text(), conn
    )
print(ranked.to_string(index=False))
```

## Dashboard and metric definitions

All six existing dashboard pages are retained: executive overview, channel performance, customer segment analysis, campaign detail, statistical comparison, and data & definitions.

Date filters select **campaign start cohorts**, not contact dates. Spend is counted once per campaign; revenue comes from completed purchases linked to selected contacts. No extra conversion window is imposed. Conversion rate is converted contacts / delivered contacts. The statistical comparison uses the original Wilson intervals and chi-square guardrails because observational comparisons do not establish causal lift. See Data & Definitions in the app and the dataset README for more details.

## Validate the integration

```bash
python -m unittest discover -s tests -v
```

Regression tests build SQLite from the bundled data and independently compare SQL results with the original Pandas calculation for full and filtered datasets (including inclusive date boundaries and empty filters). They also check the keys, row counts, integrity, parameter binding, standalone SQL ranking, and run all six pages through Streamlit's AppTest.

## Deployment

For Streamlit Community Cloud, select this repository, the branch containing the SQLite implementation, and the entry point `app.py`. No Streamlit secrets are required. The database is generated from the checked-in CSVs on startup and can be rebuilt after a restart/redeploy; this is a read-only analytics dashboard, not a persistent multi-user cloud database. Existing deployments configured for `main` keep running the old version until the changes are merged into `main` or the deployment is switched to the new branch.

This is a dashboard deliverable with integrated SQL analytics, not the full separate notebook or recommendation one-pager required by the original case study.
