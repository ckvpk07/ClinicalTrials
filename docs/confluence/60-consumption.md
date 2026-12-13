> **Generated from the repo:** `docs/confluence/60-consumption.md`. Edit it there, not here; changes made here are overwritten on the next publish.

# Consumption

## Primary dataset

`CLINICAL_TRIALS.MART.SPONSOR_TRIAL_SUMMARY`: one row per sponsor class with `TOTAL_TRIALS`, `EARLY_STOPPED_TRIALS`, `CLOSED_TRIALS` and `EARLY_STOP_RATE`. The metric definitions are on the Data Model & dbt page.

The detail-level table `STAGING.FCT_STUDY_INTERVENTIONS` has one row per study × intervention × phase, for drill-down.

## Streamlit: Clinical Trials Explorer (prototype)

**Folder:** `streamlit_app/`

| File | Purpose |
|---|---|
| `app.py` | Wide-layout page. It confirms the Snowflake session (user, role, database and schema shown as metrics), then shows `MART.SPONSOR_TRIAL_SUMMARY` as a table. |
| `snowflake_connection.py` | Key-pair connection built from `SNOWFLAKE_*` environment variables, the same pattern as the loader |
| `test_snowflake.py`, `test_openai.py` | Connectivity checks |

Run it locally:

```
cd streamlit_app
streamlit run app.py
```

The `SNOWFLAKE_*` environment variables must be set before running it.

## S3 export (Airflow)

DAG `clinical_trials_snowflake_to_s3` uses `SnowflakeToS3Operator` and the stage `RAW.S3_UNLOAD_STAGE`:

| Task | Source | Output |
|---|---|---|
| `unload_sponsor_trial_summary` | `MART.SPONSOR_TRIAL_SUMMARY` | Parquet under `sponsor_trial_summary/dt=<run date>/`; fails if empty |
| `unload_studies_csv` | `SELECT * FROM STAGING.STG_CTGOV_STUDIES` | One gzipped CSV, `stg_ctgov_studies/dt=<run date>/studies` (up to 1 GB) |

The `dt=YYYY-MM-DD` folders work as Hive-style partitions for downstream readers such as Athena and Spark.
