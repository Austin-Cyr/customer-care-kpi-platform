from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys

from airflow import DAG
from airflow.operators.python import PythonOperator

PROJECT_ROOT = Path("/opt/airflow/project")


def _run_python_script(script_rel_path: str, batch_date: str) -> None:
    script_path = PROJECT_ROOT / script_rel_path
    cmd = [sys.executable, str(script_path), "--batch-date", batch_date]
    completed = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    if completed.stdout:
        print(completed.stdout)
    if completed.stderr:
        print(completed.stderr)


with DAG(
    dag_id="care_kpi_slice1_daily_pipeline",
    start_date=datetime(2026, 12, 7),
    schedule="@daily",
    catchup=False,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
    },
    tags=["snowflake", "customer-care", "slice1"],
) as dag:
    ingest_and_dq = PythonOperator(
        task_id="ingest_raw_and_dq",
        python_callable=_run_python_script,
        op_kwargs={
            "script_rel_path": "scripts/load_slice1_raw.py",
            "batch_date": "{{ ds }}",
        },
    )

    transform_marts = PythonOperator(
        task_id="run_transforms",
        python_callable=_run_python_script,
        op_kwargs={
            "script_rel_path": "scripts/run_transforms.py",
            "batch_date": "{{ ds }}",
        },
    )

    ingest_and_dq >> transform_marts