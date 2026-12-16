import argparse
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
import snowflake.connector

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv_if_present(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_private_key(pem_path: Path) -> bytes:
    private_key = serialization.load_pem_private_key(
        pem_path.read_bytes(), password=None
    )
    return private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def main() -> None:
    load_dotenv_if_present(REPO_ROOT / ".env")
    parser = argparse.ArgumentParser(description="Execute native dbt project in Snowflake.")
    parser.add_argument("--batch-date", required=True)
    parser.add_argument(
        "--dbt-project",
        default=os.environ.get(
            "SNOWFLAKE_DBT_PROJECT",
            "DEV_CARE_KPI_DB.MARTS.CARE_KPI_DBT_PROJECT",
        ),
    )
    parser.add_argument("--dbt-args", default="build")
    args = parser.parse_args()

    account = f"{os.environ['SNOWFLAKE_ORG_NAME']}-{os.environ['SNOWFLAKE_ACCOUNT_NAME']}"
    private_key_der = load_private_key(Path(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"]))

    conn = snowflake.connector.connect(
        account=account,
        user=os.environ["SNOWFLAKE_USER"],
        private_key=private_key_der,
        role=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "DEV_CARE_KPI_WH"),
        database=os.environ.get("SNOWFLAKE_DATABASE", "DEV_CARE_KPI_DB"),
    )
    try:
        with conn.cursor() as cur:
            sql = f"EXECUTE DBT PROJECT {args.dbt_project} ARGS = '{args.dbt_args}'"
            print(f"[batch_date={args.batch_date}] Running in Snowflake: {sql}")
            cur.execute(sql)
            for row in cur.fetchall():
                print(row)
    finally:
        conn.close()


if __name__ == "__main__":
    main()