> **Generated from the repo:** `docs/confluence/30-orchestration.md`. Edit it there, not here; changes made here are overwritten on the next publish.

# Orchestration

| Mechanism | Status | Trigger |
|---|---|---|
| Windows Task Scheduler + `run_clinical_trials_pipeline.bat` | **Production** | Monthly, first Monday, 00:00 (IST) |
| Apache Airflow 3 (Docker) | Built | Manual (`schedule=None`) |
| Snowpark Container Services jobs | Built | Manual |
| Fivetran sync | Under validation | Fivetran sync frequency |

## Windows Task Scheduler (production)

- **Task definition:** `Clinical Trials Data Pipeline schedule.xml`, which runs `D:\ClinicalTrials\run_clinical_trials_pipeline.bat`.
- **Steps in the batch script:**
  1. Set the `SNOWFLAKE_*` environment variables and the private-key path.
  2. Activate `D:\ClinicalTrials\.venv`.
  3. Run `python extract_clinical_trials.py` from `Python API/`.
  4. Run `dbt build --select +stg_ctgov_studies+ --target dev` from `clinical_trials_dbt/`.
- Any non-zero exit code stops the script with `exit /b 1`, so dbt never runs after a failed load.

## Apache Airflow

**Folder:** `airflow/`. It's the official Airflow 3.3.2 docker-compose stack (CeleryExecutor, Postgres 16, Redis 7.2), built from `airflow/Dockerfile`, which adds `dbt-core` and `dbt-snowflake`.

### Mounts

| Host | Container |
|---|---|
| `../Python API` | `/opt/airflow/project` (imported by the ingestion DAG) |
| `../clinical_trials_dbt` | `/opt/airflow/dbt/clinical_trials_dbt` |
| `../svc_clinical_ingest_key.p8` | `/opt/airflow/secrets/...` (read-only) |
| `./dbt/profiles.yml` | `/home/airflow/.dbt/profiles.yml` (read-only) |

The Snowflake environment variables come from `airflow/.env`, which is not committed.

### Pipeline DAGs

| DAG | Tasks | Notes |
|---|---|---|
| `clinical_trials_pipeline` | `extract_and_load` (PythonOperator calling the loader's `main()`) → `trigger_dbt` | Starts the dbt DAG without waiting for it to finish |
| `clinical_trials_dbt` | `dbt_build` (BashOperator) | Same `dbt build` selector as production |
| `clinical_trials_snowflake_to_s3` | `unload_sponsor_trial_summary`, `unload_studies_csv` | Uses the custom `SnowflakeToS3Operator`; see Consumption |

Other DAGs in `airflow/dags/` (`CT.py`, `Clinical_trials_learning.py`, `hello_airflow.py`, `connection_learning.py`, `variable_learning.py`, `snowflake_connection_test.py`) are learning and test DAGs, not part of the pipeline.

### Custom plugin

`airflow/plugins/operators/snowflake_to_s3.py` contains **`SnowflakeToS3Operator`**, which runs `COPY INTO @stage/prefix` so that Snowflake writes to S3 directly.
- Data never passes through the Airflow worker, and Airflow needs no AWS credentials.
- It takes either `table` or `sql`, plus a format (`PARQUET`, `CSV` gzip or `JSON` gzip), with options for `header`, `overwrite`, `single`, `max_file_size` and `fail_on_empty`.
- It validates identifiers and prefixes against regexes after templating, and pushes rows and bytes unloaded and the query id to XCom.

## Snowpark Container Services

`container/job1.yaml` (ingestion) and `container/dbt-job.yaml` (dbt) are job specs that run the images from `CLINICAL_TRIALS.CONTAINER_ARTIFACTS.PIPELINE_IMAGES`. They need no host-side scheduler: run them as Snowflake job services, or schedule them with a Snowflake task. See Ingestion, Option 3.

## Running more than one

Only one ingestion mechanism should be active, because both the batch script and the Airflow `extract_and_load` task truncate `RAW.RAW_CTGOV_STUDIES`. When Fivetran goes live, keep only a dbt trigger that runs after each Fivetran sync.
