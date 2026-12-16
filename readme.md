# Customer Care KPI Platform (Slice 1)

An end-to-end batch data engineering pipeline for **Customer Care KPIs**—ingesting daily operational CSV batches (`PHONE_STATS` and `TIME_MANAGEMENT`), running data quality checks, transforming data in **Snowflake** via a **dbt** project, orchestrating workflows with **Apache Airflow**, provisioning cloud objects with **Terraform**, and visualizing metrics in **Snowsight Dashboard**.

---

## Architecture & Data Flow

```text
Daily CSV Batches (data/incoming/batch_date=YYYY-MM-DD)
       │
       ▼
[1. Ingestion & Raw DQ]  scripts/load_slice1_raw.py (PUT → DELETE batch_date → COPY INTO)
       │
       ▼
Snowflake RAW Layer      DEV_CARE_KPI_DB.RAW (PHONE_STATS, TIME_MANAGEMENT)
       │
       ▼
[2. dbt Build & Tests]   scripts/trigger_snowflake_dbt.py → EXECUTE DBT PROJECT CARE_KPI_DBT_PROJECT
       │
       ├──► STAGING (Views)  : Deduplicated records via QUALIFY ROW_NUMBER()
       └──► MARTS (Tables) : FCT_AGENT_DAILY_KPIS & FCT_TEAM_DAILY_KPIS
       │
       ▼
Snowsight Charts & Dashboards (Team trends, agent comparisons, KPI scorecards)
```

---

## Tech Stack

* **Cloud Data Warehouse & BI:** Snowflake (`DEV_CARE_KPI_DB`, `RAW` / `STAGING` / `MARTS` / `AUDIT` schemas, `XSMALL` warehouse with auto-suspend/resume) and Snowsight charts/dashboards.
* **Transformations & Testing:** dbt (`CARE_KPI_DBT_PROJECT`) with `{{ source() }}` / `{{ ref() }}` lineage, staging views, mart tables, and schema/data tests.
* **Ingestion & Automation:** Python (`snowflake-connector-python`, `cryptography` for RSA `.p8` key-pair auth, `argparse`, `.env` configuration).
* **Orchestration:** Apache Airflow (`care_kpi_slice1_daily_pipeline`) running in Docker (`airflow/`).
* **Infrastructure as Code:** Terraform (`terraform/`) managing Snowflake databases, schemas, warehouse, roles/grants, file formats, and stages.

---

## Key Engineering Decisions & Trade-Offs

* **Infrastructure-as-Code First (Terraform):** Provisioned the Snowflake database, layered schemas (`RAW`, `STAGING`, `MARTS`, `AUDIT`), `XSMALL` warehouse (60s auto-suspend), RBAC grants, file format, and internal stage before running loads or transformations—keeping environments reproducible and cost-controlled.
* **Idempotent Batch Loads & Staging Deduplication:** `load_slice1_raw.py` scopes ingestion by `--batch-date` (`PUT` $\rightarrow$ batch-scoped `DELETE` $\rightarrow$ `COPY INTO`), while staging models deduplicate records using `QUALIFY ROW_NUMBER() ... = 1` so re-runs and backfills do not inflate counts.
* **Native Snowflake dbt Execution (`EXECUTE DBT PROJECT`):** Authoring dbt files locally in Git and executing `CARE_KPI_DBT_PROJECT` inside Snowflake via `trigger_snowflake_dbt.py` keeps version control clean while avoiding heavy local dbt compilation on an 8 GB RAM machine.
* **Additive Metrics to Prevent "Average of Averages" Distortion:** Mart tables store additive sums and counts (`minutes_worked`, `phone_calls_count`, `answered_calls_count`, `total_call_duration_seconds`, `total_wait_time_seconds`, etc.) so multi-day and cross-agent/cross-team ratios are computed as `SUM(numerator) / NULLIF(SUM(denominator), 0)` rather than averaging pre-computed averages.
* **Pragmatic Local Resource Handling (8 GB RAM):** When Docker Desktop / WSL 2 memory pressure or container health issues slow down local orchestration, Docker services can be stopped (`docker compose down`, quitting Docker Desktop, and `wsl --shutdown` if needed) and ingestion/dbt scripts can be executed directly in `.venv`.
* **Strict Secrets Hygiene:** Local credentials and artifacts (`.env`, `airflow/.env`, `*.p8`, `*.pem`, `terraform/terraform.tfvars`, `data/incoming/`, `.venv/`) are excluded via `.gitignore`.

---

## Repository Structure

```text
DE_CustCare_KPI/
├── airflow/                 # Docker Compose, Airflow DAG (care_kpi_slice1_daily_pipeline), config
├── dbt/                     # dbt project (models/staging, models/marts, sources.yml, schema.yml)
├── models/                  # SQL models / data quality definitions
├── scripts/                 # load_slice1_raw.py, trigger_snowflake_dbt.py, helper scripts
├── terraform/               # Snowflake infrastructure definitions
├── .gitignore
└── README.md
```

---

## Running the Pipeline

### 1. Manual / Low-Memory Local Execution (`.venv`)

```powershell
cd C:\Users\cyrau\Desktop\Austin_Projects\DE_CustCare_KPI
.\.venv\Scripts\Activate.ps1

# 1. Stage, load RAW, and run data quality checks for a batch date
python .\scripts\load_slice1_raw.py --batch-date 2026-12-09

# 2. Run dbt models and tests inside Snowflake
python .\scripts\trigger_snowflake_dbt.py --batch-date 2026-12-09
```

### 2. Orchestrated via Airflow (Docker)

```powershell
cd C:\Users\cyrau\Desktop\Austin_Projects\DE_CustCare_KPI\airflow
docker compose up -d
# Monitor care_kpi_slice1_daily_pipeline at http://localhost:8080
# Stop containers when finished to free local memory:
docker compose down
```

## Visualizing

### 1. Create summary statistic queries

### 2. Create charts from queries
