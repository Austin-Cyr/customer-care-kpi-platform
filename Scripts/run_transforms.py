import argparse
import os
from pathlib import Path
import sys
import time

from cryptography.hazmat.primitives import serialization
import snowflake.connector

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Explicit topological execution order:
# 1. STAGING views/models from RAW tables
# 2. Agent-level daily KPI mart from STAGING
# 3. Team-level daily KPI mart from agent daily KPI mart
DEFAULT_MODELS: list[str] = [
    "models/stg_phone_stats.sql",
    "models/stg_time_management.sql",
    "models/fct_agent_daily_kpis.sql",
    "models/fct_team_daily_kpis.sql",
]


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
        schema=args.schema,
    )


def split_sql_statements(sql_text: str) -> list[str]:
    """Split SQL text on semicolons while ignoring empty/comment-only chunks."""
    statements: list[str] = []
    for chunk in sql_text.split(";"):
        cleaned = "\n".join(
            line for line in chunk.splitlines() if line.strip() and not line.strip().startswith("--")
        ).strip()
        if cleaned:
            statements.append(cleaned)
    return statements


def resolve_model_path(repo_root: Path, model_arg: str) -> Path:
    candidate = Path(model_arg)
    if candidate.is_absolute():
        return candidate
    if candidate.exists():
        return candidate.resolve()
    return (repo_root / candidate).resolve()


def run_sql_file(cur, sql_path: Path, batch_date: str | None) -> int:
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL model file not found: {sql_path}")

    raw_sql = sql_path.read_text(encoding="utf-8")
    statements = split_sql_statements(raw_sql)
    if not statements:
        raise ValueError(f"SQL model file contains no executable statements: {sql_path}")

    for stmt in statements:
        # Support optional {{ batch_date }} placeholder if a model uses it
        if "{{ batch_date }}" in stmt:
            if not batch_date:
                raise ValueError(
                    f"Model '{sql_path.name}' uses {{{{ batch_date }}}}, but --batch-date was not provided."
                )
            cur.execute(stmt.replace("{{ batch_date }}", "%s"), (batch_date,))
        else:
            cur.execute(stmt)

    return len(statements)


def parse_args() -> argparse.Namespace:
    load_dotenv_if_present(REPO_ROOT / ".env")
    parser = argparse.ArgumentParser(
        description="Run Snowflake STAGING and MARTS SQL transformation models in dependency order."
    )
    parser.add_argument(
        "--batch-date",
        default=None,
        help="Optional batch/KPI date (YYYY-MM-DD) for logging or models using {{ batch_date }}.",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=DEFAULT_MODELS,
        help="Ordered list of SQL model paths to execute (defaults to full STAGING -> MARTS chain).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate model files and print execution order without connecting or running SQL.",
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
    parser.add_argument(
        "--warehouse",
        default=os.environ.get("SNOWFLAKE_WAREHOUSE", "DEV_CARE_KPI_WH"),
    )
    parser.add_argument(
        "--database",
        default=os.environ.get("SNOWFLAKE_DATABASE", "DEV_CARE_KPI_DB"),
    )
    parser.add_argument(
        "--schema",
        default=os.environ.get("SNOWFLAKE_TRANSFORM_SCHEMA", "STAGING"),
        help="Default session schema when connecting (SQL models can still qualify schemas explicitly).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    resolved_models = [resolve_model_path(REPO_ROOT, m) for m in args.models]

    if args.dry_run:
        print("Dry run — planned model execution order:")
        for idx, path in enumerate(resolved_models, start=1):
            exists = path.exists()
            print(f"  {idx}. {path} (exists={exists})")
            if not exists:
                raise FileNotFoundError(f"Missing SQL model: {path}")
        return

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

    conn = get_connection(args)
    started_all = time.perf_counter()
    try:
        with conn.cursor() as cur:
            cur.execute("BEGIN")
            for idx, model_path in enumerate(resolved_models, start=1):
                model_start = time.perf_counter()
                stmt_count = run_sql_file(cur, model_path, args.batch_date)
                elapsed = time.perf_counter() - model_start
                print(
                    f"[{idx}/{len(resolved_models)}] Executed {model_path.name} "
                    f"({stmt_count} stmt) in {elapsed:.2f}s"
                )
            cur.execute("COMMIT")

        total_elapsed = time.perf_counter() - started_all
        batch_msg = f" for batch_date={args.batch_date}" if args.batch_date else ""
        print(f"Successfully ran {len(resolved_models)} transform models{batch_msg} in {total_elapsed:.2f}s.")
    except Exception:
        try:
            with conn.cursor() as cur:
                cur.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()