import argparse
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
import snowflake.connector

REPO_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {"target", "logs", "dbt_packages", "__pycache__", ".git"}
SKIP_EXTENSIONS = {".pyc", ".pyo", ".DS_Store"}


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


def collect_files(local_dir: Path) -> list[Path]:
    files: list[Path] = []
    for root, dirs, filenames in os.walk(local_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in sorted(filenames):
            fpath = Path(root) / fname
            if fpath.suffix in SKIP_EXTENSIONS:
                continue
            files.append(fpath)
    return files


def upload_directory_to_stage(
    cur,
    local_dir: Path,
    stage_root: str,
    prefix: str,
) -> int:
    if not local_dir.exists() or not local_dir.is_dir():
        raise FileNotFoundError(f"Local dbt directory not found: {local_dir}")

    files = collect_files(local_dir.resolve())
    if not files:
        raise ValueError(f"No files found to upload under: {local_dir}")

    clean_prefix = prefix.strip("/")
    uploaded_count = 0

    for file_path in files:
        rel_parent = file_path.parent.relative_to(local_dir.resolve())
        rel_parent_posix = "" if str(rel_parent) == "." else rel_parent.as_posix()

        target_parts = [p for p in [stage_root.strip("/"), clean_prefix, rel_parent_posix] if p]
        target_stage_path = "/".join(target_parts)

        local_uri = file_path.as_posix()
        # AUTO_COMPRESS=FALSE keeps original filenames (.yml, .sql) intact for dbt
        put_sql = (
            f"PUT 'file:///{local_uri}' "
            f"@{target_stage_path} "
            f"AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
        )
        cur.execute(put_sql)
        uploaded_count += 1
        print(f"Uploaded: {file_path.relative_to(local_dir.resolve()).as_posix()} -> @{target_stage_path}/")

    return uploaded_count


def main() -> None:
    load_dotenv_if_present(REPO_ROOT / ".env")

    parser = argparse.ArgumentParser(
        description="Upload local dbt folder tree to a Snowflake stage preserving subdirectories."
    )
    parser.add_argument(
        "--dbt-dir",
        default=str(REPO_ROOT / "dbt"),
        help="Path to local dbt project folder (default: <repo>/dbt)",
    )
    parser.add_argument(
        "--stage",
        default="DEV_CARE_KPI_DB.MARTS.DBT_PROJECT_STAGE",
        help="Fully qualified Snowflake stage name",
    )
    parser.add_argument(
        "--prefix",
        default="care_kpi_dbt",
        help="Subfolder path inside the stage (default: care_kpi_dbt)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List files and target stage destinations without connecting or uploading",
    )
    parser.add_argument(
        "--private-key-path",
        default=os.environ.get(
            "SNOWFLAKE_PRIVATE_KEY_PATH",
            r"C:\Users\cyrau\Desktop\Austin_projects\private-keys\.ssh\snowflake\rsa_key.p8",
        ),
    )
    parser.add_argument("--org-name", default=os.environ.get("SNOWFLAKE_ORG_NAME", ""))
    parser.add_argument("--account-name", default=os.environ.get("SNOWFLAKE_ACCOUNT_NAME", ""))
    parser.add_argument("--user", default=os.environ.get("SNOWFLAKE_USER", ""))
    parser.add_argument("--role", default=os.environ.get("SNOWFLAKE_ROLE", "SYSADMIN"))
    parser.add_argument(
        "--warehouse", default=os.environ.get("SNOWFLAKE_WAREHOUSE", "DEV_CARE_KPI_WH")
    )
    parser.add_argument(
        "--database", default=os.environ.get("SNOWFLAKE_DATABASE", "DEV_CARE_KPI_DB")
    )
    parser.add_argument("--schema", default="MARTS")
    args = parser.parse_args()

    local_dir = Path(args.dbt_dir)
    if args.dry_run:
        files = collect_files(local_dir.resolve())
        clean_prefix = args.prefix.strip("/")
        for f in files:
            rel_parent = f.parent.relative_to(local_dir.resolve())
            rel_posix = "" if str(rel_parent) == "." else rel_parent.as_posix()
            dest = "/".join([p for p in [args.stage.strip("/"), clean_prefix, rel_posix] if p])
            print(f"[DRY RUN] {f.relative_to(local_dir.resolve()).as_posix()} -> @{dest}/")
        return

    missing = [
        flag
        for flag, val in [
            ("--org-name", args.org_name),
            ("--account-name", args.account_name),
            ("--user", args.user),
        ]
        if not val
    ]
    if missing:
        raise ValueError(f"Missing required Snowflake connection parameters: {', '.join(missing)}")

    conn = get_connection(args)
    try:
        with conn.cursor() as cur:
            count = upload_directory_to_stage(
                cur=cur,
                local_dir=local_dir,
                stage_root=args.stage,
                prefix=args.prefix,
            )
        print(f"Done. Uploaded {count} file(s) to @{args.stage}/{args.prefix.strip('/')}/")
    finally:
        conn.close()


if __name__ == "__main__":
    main()