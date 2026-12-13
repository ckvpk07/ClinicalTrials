> **Generated from the repo:** `docs/confluence/40-cicd.md`. Edit it there, not here; changes made here are overwritten on the next publish.

# CI/CD

Every pull request on the GitHub repo is checked by Jenkins. The result shows on the PR as the **`continuous-integration/jenkins/pr-merge`** status check, and branch protection on `main` can require it to pass.

## Jenkins setup

| Item | Value |
|---|---|
| Controller | `ci/jenkins/Dockerfile`: `jenkins/jenkins:2.580.1-lts-jdk21` with dbt installed in `/opt/dbt` |
| dbt versions | `dbt-core 1.12.6`, `dbt-snowflake 1.12.3` (`ci/jenkins/requirements-dbt.txt`) |
| Run | `docker compose -f ci/jenkins/docker-compose.yml up -d --build`, bound to `127.0.0.1:8081` |
| State | External volume `jenkins_home` (jobs and credentials survive rebuilds) |
| Network | Also joins `jenkins-vault-net` to reach HashiCorp Vault |
| Job | Multibranch `clinical-trials-dbt-pr` (`ci/jenkins/jobs/clinical-trials-dbt-pr/config.xml`) |
| Trigger | GitHub scan every 5 min, or a webhook (through ngrok when Jenkins runs locally) |

## Pipeline: `ci/Jenkinsfile.dbt`

```
Environment ─► dbt deps (if packages.yml) ─► dbt parse ─► dbt build (Snowflake)
                                              all branches   PRs only, when enabled
```

| Stage | Runs when | Snowflake? | Catches |
|---|---|---|---|
| Environment | Always | No | Prints the dbt version and commit |
| dbt deps | `packages.yml` or `dependencies.yml` exists | No | Package resolution |
| dbt parse | Every branch and PR | No | Jinja and YAML errors, broken `ref()` / `source()`, bad configs |
| dbt build | PR **and** global environment variable `DBT_CI_SNOWFLAKE=enabled` | Yes | SQL errors and failing tests |

### Isolated PR builds

- Target `ci` with schema `CI_PR_<CHANGE_ID>`, so models build into `CI_PR_<n>_STAGING` and `CI_PR_<n>_MART`.
- `drop_ci_schemas` runs **before** the build, to clear leftovers from an interrupted run, and **always after** it.
- Identity: `SVC_DBT_CI` / `DBT_CI_ROLE` on `COMPUTE_WH`. The private key comes from the Jenkins secret-file credential `snowflake-dbt-ci-private-key`. `SNOWFLAKE_ACCOUNT` is a Jenkins global environment variable and is not stored in the repo.

### Pipeline options

30-minute timeout. A new build aborts the previous build of the same PR. Jenkins keeps the last 20 builds. `manifest.json`, `run_results.json` and `dbt.log` are archived, and the workspace is cleaned afterwards.

## Other files

| File | Purpose |
|---|---|
| `Jenkinsfile` (root) | First smoke-test pipeline: checkout and list files only |
| `ci/Dockerfile` | Standalone dbt image (`python:3.13-slim`, dbt-core 1.12.2 / dbt-snowflake 1.12.0) |
| `jenkins-clinicaltrials.hcl` | Vault policy: read-only on `secret/data/clinicaltrials/dev` |

## Run the CI check locally

```
cd clinical_trials_dbt
DBT_PROFILES_DIR=../ci/dbt dbt parse --target ci
```

## Not yet covered

- No automated deploy to `dev`/prod after merge. Production dbt runs on the schedule described under Orchestration.
- No CI for the Python loader, Airflow DAGs, container images or Terraform.
