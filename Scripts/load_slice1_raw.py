import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import sys

from cryptography.hazmat.primitives import serialization
import snowflake.connector

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

    
from models.dq_checks import run_raw_dq_checks


@dataclass(frozen=True)
class DatasetSpec:
    filename: str
    table_name: str
    columns: list[str]
    expressions: list[str]


DATASET_SPECS: dict[str, DatasetSpec] = {
    "phone_stats": DatasetSpec(
        filename="phone_stats.csv",
        table_name="DEV_CARE_KPI_DB.RAW.PHONE_STATS",
        columns=[
            "call_id",
            "agent_name",
            "team_name",
            "call_date",
            "call_direction",
            "call_duration_seconds",
            "wait_time_seconds",
            "call_outcome",
            "is_refused_or_unanswered",
            "batch_date",
            "created_at",
        ],
        expressions=[
            "$1",
            "$2",
            "$3",
            "$4::DATE",
            "$5",
            "$6::NUMBER(38,0)",
            "$7::NUMBER(38,0)",
            "$8",
            "$9::BOOLEAN",
            "$10::DATE",
            "$11::TIMESTAMP_NTZ",
        ],
    ),
    "time_management": DatasetSpec(
        filename="time_management.csv",
        table_name="DEV_CARE_KPI_DB.RAW.TIME_MANAGEMENT",
        columns=[
            "agent_name",
            "team_name",
            "work_date",
            "minutes_worked",
            "batch_date",
            "created_at",
        ],
        expressions=[
            "$1",
            "$2",
            "$3::DATE",
            "$4::NUMBER(10,2)",
            "$5::DATE",
            "$6::TIMESTAMP_NTZ",
        ],
    ),
}


def resolve_batch_folder(data_dir: Path, batch_date: str) -> Path:
    hive_folder = data_dir / f"batch_date={batch_date}"
    if hive_folder.exists():
        return hive_folder

    plain_folder = data_dir / batch_date
    if plain_folder.exists():
        return plain_folder

    raise FileNotFoundError(
        f"Batch folder not found. Checked '{hive_folder}' and '{plain_folder}'."
    )


def load_private_key(pem_path: Path) -> bytes:
    pem_bytes = pem_path.read_bytes()
    private_key = serialization.load_pem_private_key(pem_bytes, password=None)
    return private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def get_connection(args: argparse.Namespace) -> snowflake.connector.SnowflakeConnection:
    account = f"{args.org_name}-{args.account_name}"
    private_key_der = load_private_key(Path(args.private_key_path))

    return snowflake.connector.connect(
        account=account,
        user=args.user,
        private_key=private_key_der,
        role=args.role,
        warehouse=args.warehouse,
        database=args.database,
        schema="RAW",
    )


def stage_and_load_file(
    cur,
    local_file: Path,
    stage_prefix: str,
    spec: DatasetSpec,
    batch_date: str,
) -> None:
    if not local_file.exists():
        raise FileNotFoundError(f"Missing input file: {local_file}")

    if len(spec.columns) != len(spec.expressions):
        raise ValueError(
            f"Column/expression count mismatch for {spec.table_name}: "
            f"{len(spec.columns)} columns vs {len(spec.expressions)} expressions"
        )

    # Normalize Windows backslashes for Snowflake PUT file:// URIs
    local_uri_path = local_file.resolve().as_posix()
    put_sql = (
        f"PUT 'file://{local_uri_path}' "
        f"@{stage_prefix}/ "
        f"AUTO_COMPRESS=TRUE OVERWRITE=TRUE"
    )
    cur.execute(put_sql)

    # Snowflake appends .gz when AUTO_COMPRESS=TRUE
    staged_file_pattern = f"@{stage_prefix}/{local_file.name}.gz"

    delete_sql = f"DELETE FROM {spec.table_name} WHERE batch_date = %s"
    cur.execute(delete_sql, (batch_date,))

    cols_sql = ", ".join(spec.columns + ["source_file_name"])
    exprs_sql = ", ".join(spec.expressions + ["METADATA$FILENAME"])

    copy_sql = f"""
        COPY INTO {spec.table_name} ({cols_sql})
        FROM (
            SELECT {exprs_sql}
            FROM {staged_file_pattern}
        )
        FILE_FORMAT = (FORMAT_NAME = DEV_CARE_KPI_DB.RAW.CSV_INCOMING_FF)
        ON_ERROR = 'ABORT_STATEMENT'
    """
    cur.execute(copy_sql)


def load_dotenv_if_present(dotenv_path: Path = Path(".env")) -> None:
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def main() -> None:
    load_dotenv_if_present(Path(__file__).resolve().parent.parent / ".env")
    parser = argparse.ArgumentParser(description="Load Slice 1 CSV batch into Snowflake RAW.")
    parser.add_argument("--batch-date", required=True, help="Batch date in YYYY-MM-DD format")
    parser.add_argument(
        "--data-dir",
        default="data/incoming",
        help="Base incoming directory containing <batch_date>/ or batch_date=<batch_date>/ subfolders",
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=list(DATASET_SPECS.keys()),
        default=list(DATASET_SPECS.keys()),
        help="Datasets to load (defaults to all configured datasets)",
    )
    parser.add_argument(
        "--private-key-path",
        default=os.environ.get(
            "SNOWFLAKE_PRIVATE_KEY_PATH",
            r"C:\Users\cyrau\Desktop\Austin_projects\private-keys\.ssh\snowflake\rsa_key.p8",
        ),
        help="Path to unencrypted PKCS#8 private key (.p8)",
    )
    parser.add_argument("--org-name", default=os.environ.get("SNOWFLAKE_ORG_NAME", ""))
    parser.add_argument("--account-name", default=os.environ.get("SNOWFLAKE_ACCOUNT_NAME", ""))
    parser.add_argument("--user", default=os.environ.get("SNOWFLAKE_USER", ""))
    parser.add_argument("--role", default=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"))
    parser.add_argument("--warehouse", default=os.environ.get("SNOWFLAKE_WAREHOUSE", "DEV_CARE_KPI_WH"))
    parser.add_argument("--database", default=os.environ.get("SNOWFLAKE_DATABASE", "DEV_CARE_KPI_DB"))
    args = parser.parse_args()

    missing = [
        name
        for name, val in [
            ("--org-name", args.org_name),
            ("--account-name", args.account_name),
            ("--user", args.user),
        ]
        if not val
    ]
    if missing:
        raise ValueError(f"Missing required Snowflake connection parameters: {', '.join(missing)}")

    batch_folder = resolve_batch_folder(Path(args.data_dir), args.batch_date)
    stage_prefix = f"DEV_CARE_KPI_DB.RAW.RAW_INCOMING_STAGE/{args.batch_date}"

    conn = get_connection(args)
    try:
        with conn.cursor() as cur:
            cur.execute("BEGIN")
            for dataset_key in args.datasets:
                spec = DATASET_SPECS[dataset_key]
                stage_and_load_file(
                    cur=cur,
                    local_file=batch_folder / spec.filename,
                    stage_prefix=stage_prefix,
                    spec=spec,
                    batch_date=args.batch_date,
                )
            cur.execute("COMMIT")
        print(
            f"Successfully loaded Slice 1 batch {args.batch_date} "
            f"({', '.join(args.datasets)}) into RAW."
        )
        with conn.cursor() as cur:
            run_raw_dq_checks(
                cur=cur,
                batch_date=args.batch_date,
                datasets=args.datasets,
                strict=False,
            )
    except Exception:
        with conn.cursor() as cur:
            cur.execute("ROLLBACK")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()