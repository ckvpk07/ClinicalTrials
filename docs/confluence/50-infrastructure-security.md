> **Generated from the repo:** `docs/confluence/50-infrastructure-security.md`. Edit it there, not here; changes made here are overwritten on the next publish.

# Infrastructure & Security

## Terraform: Fivetran

**Folder:** `fivetran_terraform/`. Provider `fivetran/fivetran` 1.9.46. The provider reads its API credentials from environment variables.

| Resource | Purpose |
|---|---|
| `fivetran_group.clinical_trials` | Group `clinical_trials_terraform` |
| `fivetran_destination.snowflake` | Snowflake destination, database `CLINICAL_TRIALS`, user `FIVETRAN_USER`, role `FIVETRAN_ROLE`, **key-pair auth** |
| `fivetran_connector.postgres` | **Lab only:** Postgres CDC (`WAL_PGOUTPUT`, slot `fivetran_slot`, publication `fivetran_pub`) from the local `fivetran_lab` Postgres exposed through ngrok |

| Variable | Sensitive | Meaning |
|---|---|---|
| `private_key_path` | yes | Path to `FIVETRAN_USER`'s private key |
| `postgres_password` | yes | Password for the lab Postgres replication user |

> The ClinicalTrials.gov connector is a Connector SDK connector, deployed with `fivetran deploy`, not with Terraform. The Postgres connector is a lab exercise and not part of the pipeline.

## Snowflake authentication

All automated access uses **RSA key-pair auth**. The code loads a PEM key, converts it to DER/PKCS8 and passes it to the connector.

| Runtime | Where the private key lives |
|---|---|
| Local / Task Scheduler | Key file outside version control; path in `SNOWFLAKE_PRIVATE_KEY_PATH` |
| Airflow | Key file mounted read-only into the containers |
| Snowpark Container Services | Snowflake secret `CONTAINER_ARTIFACTS.SVC_CLINICAL_INGEST_KEY`, mounted at `/run/secrets/snowflake` |
| Jenkins | Secret-file credential `snowflake-dbt-ci-private-key` |
| Fivetran | Given to the destination through Terraform `file(var.private_key_path)` |

### Secret stores being evaluated

- **HashiCorp Vault:** the Jenkins controller is on `jenkins-vault-net`, and policy `jenkins-clinicaltrials.hcl` grants read on `secret/data/clinicaltrials/dev`.
- **AWS Secrets Manager:** `Python API/test_aws_snowflake_connection.py` reads secret `dev/snowflake` and uses it to connect. This is a connectivity test only.

### Rules

- Never commit private keys (`*.p8`), `config.json` files containing credentials, `airflow/.env`, `configuration.json` (Fivetran) or Terraform state.
- Only the public key (`svc_clinical_ingest_key.pub`) may be kept in the repo.
- Give each runtime its own service user and least-privilege role (`SVC_CLINICAL_INGEST`, `SVC_DBT_CI`, `FIVETRAN_USER`).

## Snowflake roles and access

| Role | Needs |
|---|---|
| `CLINICAL_INGEST_ROLE` | Write `RAW`; create and replace in `STAGING` and `MART` (it also runs dbt); `COMPUTE_WH` |
| `DBT_CI_ROLE` | Read `RAW`; create schemas in `CLINICAL_TRIALS`; `COMPUTE_WH` |
| `FIVETRAN_ROLE` | Create and manage tables in `FIVETRAN_RAW` |
| Airflow role | `USAGE` on integration `S3_UNLOAD_INT`; owner of stage `RAW.S3_UNLOAD_STAGE` |

## S3 storage integration

**Setup script:** `airflow/sql/setup_s3_unload_stage.sql`. It is run once, as `ACCOUNTADMIN`.

1. Create the storage integration `S3_UNLOAD_INT`, which assumes an AWS IAM role and is limited to `s3://<bucket>/clinical_trials/`.
2. Copy `STORAGE_AWS_IAM_USER_ARN` and `STORAGE_AWS_EXTERNAL_ID` into the IAM role's trust policy.
3. Grant usage to the Airflow role, then create the external stage `RAW.S3_UNLOAD_STAGE`.
4. The IAM role needs `s3:PutObject`, `GetObject`, `DeleteObject` and `ListBucket` on that prefix.

## Local container stacks

| Stack | File | Ports |
|---|---|---|
| Airflow | `airflow/docker-compose.yaml` | 8080 (API/UI); 5555 Flower (optional) |
| Jenkins | `ci/jenkins/docker-compose.yml` | 127.0.0.1:8081 |
| Fivetran lab Postgres | `fivetran_lab/docker-compose.yml` | 5432 |

These are for local development. The Airflow compose file uses the default `airflow`/`airflow` credentials and is not hardened for production.
