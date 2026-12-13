> **Generated from the repo:** `docs/confluence/10-ingestion.md`. Edit it there, not here; changes made here are overwritten on the next publish.

# Ingestion

## Source

| | |
|---|---|
| API | `https://clinicaltrials.gov/api/v2/studies` (public, no auth) |
| Pagination | `pageSize` = 1000, follow `nextPageToken` until it is absent |
| Server-side filter | `AREA[StudyType]INTERVENTIONAL AND (AREA[Phase]PHASE2 OR AREA[Phase]PHASE3) AND AREA[StudyFirstSubmitDate]RANGE[2015-01-01, MAX]` |
| Incremental filter | adds `AND AREA[LastUpdatePostDate]RANGE[<watermark − 1 day>, MAX]` |
| Retry | Exponential backoff from 2 s, up to 5 attempts (Python loader) or 6 (Fivetran), on HTTP 429 and network errors. Fivetran also retries 5xx. |

## Option 1: Python batch loader (production)

**Code:** `Python API/extract_clinical_trials.py`. **Config:** `Python API/config.json`.

### Run sequence

1. Open a Snowflake connection with key-pair auth. Connection details come from `SNOWFLAKE_*` environment variables.
2. **Choose a mode.** Read `MAX(LAST_UPDATE_POST_DATE)` from `STAGING.FCT_STUDY_INTERVENTIONS`.
   - A value exists → **INCREMENTAL** from that date minus 1 day.
   - The table is empty or missing, or the query fails → **INITIAL** from `default_cutoff_date` (2015-01-01).
3. `TRUNCATE` `RAW.RAW_CTGOV_STUDIES`.
4. Stream API pages through a generator, so memory use doesn't grow with the result size.
5. Serialize each study to compact JSON, group into batches of 1,000 (`batch_chunk_size`), and load each batch with `write_pandas` into column `RAW_JSON`.
6. Log to the console and to `<local_log_directory>/ingestion_<timestamp>.log`.

### Configuration (`config.json`)

| Key | Value | Meaning |
|---|---|---|
| `api_configuration.target_url` | API v2 studies endpoint | Source |
| `api_configuration.page_size` | 1000 | API page size |
| `api_configuration.default_cutoff_date` | 2015-01-01 | Earliest `StudyFirstSubmitDate`; the INITIAL-mode baseline |
| `warehouse_configuration.target_table` | `RAW_CTGOV_STUDIES` | Load target (in `SNOWFLAKE_SCHEMA`) |
| `warehouse_configuration.fact_table` | `STAGING.FCT_STUDY_INTERVENTIONS` | Source of the watermark |
| `warehouse_configuration.batch_chunk_size` | 1000 | Rows per `write_pandas` call |
| `logging_configuration.*` | Log folder and file prefix | Local logs |

### Environment variables

`SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_HOST`, `SNOWFLAKE_USER`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`, `SNOWFLAKE_ROLE`, `SNOWFLAKE_PRIVATE_KEY_PATH`

### RAW table contract

| Column | Source |
|---|---|
| `RAW_JSON` | Full study document as a JSON string. dbt applies `PARSE_JSON` when the value is a VARCHAR. |
| `LOADED_DATE` | Not written by the loader. It must come from a column default on the table, because dbt deduplicates on it. |

## Option 2: Snowpark variant (built, not scheduled)

**Code:** `Python API/extract_clinical_trials_snowpark.py`

It follows the same flow and config as Option 1, using a Snowpark `Session` instead of the connector:

- The watermark query runs as a Snowpark DataFrame (`session.table(...).select(max(...))`), pushed down to Snowflake.
- Truncate uses a bound parameter: `TRUNCATE TABLE IDENTIFIER(?)`.
- Batches load with `session.write_pandas`, which raises on failure.

## Option 3: Snowpark Container Services (built, not scheduled)

**Folder:** `container/`

| File | Purpose |
|---|---|
| `Dockerfile` | `python:3.11-slim` image that runs the loader (`api-data-pipeline` image) |
| `extract_clinical_trials.py` | Container copy of the loader. Its mode check first counts RAW rows; an empty RAW forces INITIAL before the fact watermark is read. Logs go to `/tmp/logs`. |
| `job1.yaml` | Job spec for the ingestion container |
| `Dockerfile.dbt` + `entrypoint-dbt.sh` | dbt image. The entrypoint writes `profiles.yml` from environment variables, then runs `dbt build --select +stg_ctgov_studies+ --target dev`. |
| `dbt-job.yaml` | Job spec for the dbt container |

Images are pushed to the Snowflake image repository `CLINICAL_TRIALS.CONTAINER_ARTIFACTS.PIPELINE_IMAGES`. The private key is mounted from the Snowflake secret `CLINICAL_TRIALS.CONTAINER_ARTIFACTS.SVC_CLINICAL_INGEST_KEY` at `/run/secrets/snowflake/secret_string`.

> The container loader's mode logic differs from `Python API/extract_clinical_trials.py`. Keep the two in sync, or make the container build copy the file from `Python API/`.

## Option 4: Fivetran Connector SDK (under validation)

**Code:** `fivetran_clinical_trials/connector.py`. Full setup steps are in `fivetran_clinical_trials/README.md`.

| | Python loader | Fivetran connector |
|---|---|---|
| Target | `RAW.RAW_CTGOV_STUDIES` | `FIVETRAN_RAW.CTGOV_STUDIES` |
| Write mode | Truncate, then append | **Upsert by `NCT_ID`** |
| Watermark | Read from the dbt fact table | Fivetran state `last_update_post_date` |
| Checkpoint | n/a | Only after every page succeeds, so retries are safe |
| Columns | `RAW_JSON` (+ table default `LOADED_DATE`) | `NCT_ID`, `RAW_JSON`, `LAST_UPDATE_POST_DATE`, `LOADED_DATE` |
| Scheduling | Task Scheduler or Airflow | Fivetran sync frequency |

### Cut-over plan

1. Deploy the connector paused, with destination schema `FIVETRAN_RAW`.
2. Run the initial sync and check row counts and `NCT_ID` uniqueness.
3. Point the dbt source (`models/staging/sources.yml`) at `FIVETRAN_RAW.CTGOV_STUDIES` and run `dbt build`.
4. Turn off the Windows scheduled task and the Airflow `extract_and_load` task.
5. Trigger dbt after each Fivetran sync, and watch two full cycles before retiring the old loader.

> `fivetran_connector/connector.py` is an earlier prototype (10-row pages, no state). Use `fivetran_clinical_trials/` instead.
