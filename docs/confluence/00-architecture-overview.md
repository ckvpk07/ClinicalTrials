> **Generated from the repo:** `docs/confluence/00-architecture-overview.md`. Edit it there, not here; changes made here are overwritten on the next publish.
> Reflects branch `feature/terraform-cicd` as of 2026-12-13, including work not yet committed.

# Clinical Trials Data Platform: Architecture

## Purpose

The platform pulls clinical trial records from the public **ClinicalTrials.gov API v2**, lands them in **Snowflake**, transforms them with **dbt**, and publishes sponsor-level metrics.

It answers one business question:

> Which sponsor classes run the most Phase 2 and Phase 3 interventional trials, and what share of their closed trials stopped early?

## End-to-end flow

```
 ClinicalTrials.gov API v2  (public REST, paginated JSON)
            │
            │  Ingestion: one of
            │   • Python loader (batch)            ── current production path
            │   • Same loader in Snowpark Container Services
            │   • Fivetran Connector SDK           ── being validated
            ▼
 Snowflake  CLINICAL_TRIALS.RAW.RAW_CTGOV_STUDIES   (one JSON document per row)
            │
            │  dbt build --select +stg_ctgov_studies+
            ▼
 STAGING.STG_CTGOV_STUDIES         view   parse JSON, type columns, keep latest per NCT_ID
            ▼
 STAGING.INT_STUDY_INTERVENTIONS   view   flatten interventions × phases
            ▼
 STAGING.FCT_STUDY_INTERVENTIONS   table  incremental MERGE, Phase 2/3 only
            ▼
 MART.SPONSOR_TRIAL_SUMMARY        table  metrics by sponsor class
            │
            ├──► Streamlit "Clinical Trials Explorer"
            └──► S3 export (Parquet / CSV) via Airflow
```

## Components

| Layer | Technology | Status | Details |
|---|---|---|---|
| Source | ClinicalTrials.gov API v2 | Live | Ingestion |
| Ingestion | Python + Snowflake connector (`write_pandas`) | Production | Ingestion |
| Ingestion (alt.) | Snowpark variant; Snowpark Container Services job | Built, not scheduled | Ingestion |
| Ingestion (future) | Fivetran Connector SDK, upsert by `NCT_ID` | Under validation | Ingestion |
| Warehouse | Snowflake, database `CLINICAL_TRIALS` | Production | Data model & dbt |
| Transformation | dbt (Snowflake adapter) | Production | Data model & dbt |
| Scheduling | Windows Task Scheduler → batch script | Production | Orchestration |
| Orchestration (alt.) | Apache Airflow 3 (Docker, CeleryExecutor) | Manual trigger only | Orchestration |
| CI | Jenkins multibranch job (dbt parse / build) | Active on PRs | CI/CD |
| Infrastructure as code | Terraform (Fivetran provider) | Lab | Infrastructure & security |
| Consumption | Streamlit app; S3 unload operator | Prototype | Consumption |

## Snowflake layout

| Schema | Objects | Written by |
|---|---|---|
| `RAW` | `RAW_CTGOV_STUDIES`; external stage `S3_UNLOAD_STAGE` | Python loader |
| `FIVETRAN_RAW` (planned) | `CTGOV_STUDIES` | Fivetran |
| `STAGING` | `STG_CTGOV_STUDIES`, `INT_STUDY_INTERVENTIONS`, `FCT_STUDY_INTERVENTIONS` | dbt |
| `MART` | `SPONSOR_TRIAL_SUMMARY` | dbt |
| `CI_PR_<n>_*` | Short-lived copies of `STAGING` / `MART` for each pull request | Jenkins (dropped after each build) |
| `CONTAINER_ARTIFACTS` | Image repository `PIPELINE_IMAGES`; secret `SVC_CLINICAL_INGEST_KEY` | Manual setup |

## Service identities

| Identity | Role | Used by |
|---|---|---|
| `SVC_CLINICAL_INGEST` | `CLINICAL_INGEST_ROLE` | Python loader, dbt (local, Airflow, container) |
| `SVC_DBT_CI` | `DBT_CI_ROLE` | Jenkins `dbt build` stage |
| `FIVETRAN_USER` | `FIVETRAN_ROLE` | Fivetran destination |

All three use **RSA key-pair authentication**. No passwords are stored for Snowflake. See Infrastructure & security.

## Child pages

1. [Ingestion](/wiki/spaces/Project/pages/196620): API extraction, incremental logic, the four ingestion options
2. [Data Model & dbt](/wiki/spaces/Project/pages/262168): models, lineage, tests, metric definitions
3. [Orchestration](/wiki/spaces/Project/pages/65699): Task Scheduler, Airflow DAGs, container jobs
4. [CI/CD](/wiki/spaces/Project/pages/229897): Jenkins pipeline for dbt pull requests
5. [Infrastructure & Security](/wiki/spaces/Project/pages/393226): Terraform, secrets, Snowflake access, S3 integration
6. [Consumption](/wiki/spaces/Project/pages/393248): Streamlit app and S3 exports

## Known gaps

- **Ingestion and dbt depend on each other.** The loader decides between incremental and full mode by reading `MAX(LAST_UPDATE_POST_DATE)` from the dbt table `STAGING.FCT_STUDY_INTERVENTIONS`. Dropping or rebuilding that table forces a full reload.
- **The RAW table is truncated before every load.** A load that fails midway leaves `RAW` partly filled until the next run. The incremental `MERGE` in the fact table protects downstream data. The Fivetran path removes the truncate.
- **Only one ingestion path may run at a time.** The batch loader and Airflow `extract_and_load` both truncate and reload the same RAW table.
- **dbt versions differ by runtime:** 1.12.6 in Jenkins, 1.12.2 in the CI image, unpinned in Airflow and the container image.
- **The repo README is out of date.** It lists `scripts/`, `docs/` and `Python API/requirements.txt`, none of which exist.
