import argparse
import csv
import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROSTER = [
    ("Alex Rivera", "DOCUMENTATION"),
    ("Jordan Chen", "DOCUMENTATION"),
    ("Samira Patel", "DOCUMENTATION"),
    ("Devon Brooks", "CARGO"),
    ("Taylor Kim", "CARGO"),
    ("Morgan Walsh", "CARGO"),
    ("Casey Nguyen", "INCIDENT"),
    ("Riley Torres", "INCIDENT"),
    ("Jamie Foster", "INCIDENT"),
]

CALL_DIRECTIONS = ["INBOUND", "OUTBOUND"]
CALL_OUTCOMES = ["ANSWERED", "REFUSED", "NO_ANSWER", "ABANDONED"]

PHONE_HEADERS = [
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
]

TIME_HEADERS = [
    "agent_name",
    "team_name",
    "work_date",
    "minutes_worked",
    "batch_date",
    "created_at",
]


def seed_for_date(batch_date_str: str) -> int:
    digest = hashlib.sha256(batch_date_str.encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def generate_batch_rows(
    batch_date_str: str,
    created_at_str: str,
    rng: random.Random,
    inject_anomalies: bool,
) -> tuple[list[dict], list[dict]]:
    date_compact = batch_date_str.replace("-", "")
    phone_rows: list[dict] = []
    time_rows: list[dict] = []
    call_seq = 1

    for agent_name, team_name in ROSTER:
        # ~12% chance an agent has no call activity today:
        # omit from phone_stats.csv, keep in time_management.csv with 0 minutes.
        has_no_calls = rng.random() < 0.12

        if has_no_calls:
            time_rows.append(
                {
                    "agent_name": agent_name,
                    "team_name": team_name,
                    "work_date": batch_date_str,
                    "minutes_worked": 0.0,
                    "batch_date": batch_date_str,
                    "created_at": created_at_str,
                }
            )
            continue

        num_calls = rng.randint(8, 28)
        for _ in range(num_calls):
            call_id = f"CALL-{date_compact}-{call_seq:05d}"
            call_seq += 1

            direction = rng.choice(CALL_DIRECTIONS)
            outcome = rng.choices(
                CALL_OUTCOMES,
                weights=[0.78, 0.08, 0.09, 0.05],
                k=1,
            )[0]

            is_refused_or_unanswered = outcome in ("REFUSED", "NO_ANSWER")
            wait_time_seconds = (
                rng.randint(2, 180) if direction == "INBOUND" else rng.randint(0, 15)
            )

            if outcome == "ANSWERED":
                call_duration_seconds = rng.randint(45, 1800)
            elif outcome == "ABANDONED":
                call_duration_seconds = rng.randint(5, 90)
            else:
                call_duration_seconds = 0

            phone_rows.append(
                {
                    "call_id": call_id,
                    "agent_name": agent_name,
                    "team_name": team_name,
                    "call_date": batch_date_str,
                    "call_direction": direction,
                    "call_duration_seconds": call_duration_seconds,
                    "wait_time_seconds": wait_time_seconds,
                    "call_outcome": outcome,
                    "is_refused_or_unanswered": str(is_refused_or_unanswered).lower(),
                    "batch_date": batch_date_str,
                    "created_at": created_at_str,
                }
            )

        # Typical shift around 6.5 to 9.5 hours (390 to 570 minutes)
        minutes_worked = round(rng.uniform(390.0, 570.0), 2)
        time_rows.append(
            {
                "agent_name": agent_name,
                "team_name": team_name,
                "work_date": batch_date_str,
                "minutes_worked": minutes_worked,
                "batch_date": batch_date_str,
                "created_at": created_at_str,
            }
        )

    if inject_anomalies and len(phone_rows) >= 2:
        # 1. Exact duplicate call_id to test staging deduplication
        phone_rows.append(dict(phone_rows[0]))

        # 2. Negative call duration to test domain/range data quality checks
        phone_rows[1]["call_duration_seconds"] = -15

    if inject_anomalies and time_rows:
        # Duplicate agent-day record & impossible >24h minutes to test controls
        time_rows.append(dict(time_rows[0]))
        time_rows[-1]["minutes_worked"] = 1600.0

    return phone_rows, time_rows


def write_csv(path: Path, headers: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    default_date = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    parser = argparse.ArgumentParser(
        description="Generate Slice 1 daily CSV batch files with consistent YYYY-MM-DD dates."
    )
    parser.add_argument(
        "--date",
        dest="batch_date",
        default=default_date,
        help="Batch date in YYYY-MM-DD format (default: yesterday UTC).",
    )
    parser.add_argument(
        "--output-dir",
        default="data/incoming",
        help="Base directory for output CSVs (default: data/incoming).",
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=["phone_stats", "time_management"],
        default=["phone_stats", "time_management"],
        help="Datasets to generate (default: both phone_stats and time_management).",
    )
    parser.add_argument(
        "--inject-anomalies",
        action="store_true",
        help="Include duplicate records and out-of-range values to test data quality checks.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    batch_date_str = args.batch_date
    created_at_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rng = random.Random(seed_for_date(batch_date_str))
    out_dir = Path(args.output_dir) / f"batch_date={batch_date_str}"

    phone_rows, time_rows = generate_batch_rows(
        batch_date_str=batch_date_str,
        created_at_str=created_at_str,
        rng=rng,
        inject_anomalies=args.inject_anomalies,
    )

    print(f"Generated batch_date={batch_date_str} in {out_dir}")

    if "phone_stats" in args.datasets:
        phone_path = out_dir / "phone_stats.csv"
        write_csv(phone_path, PHONE_HEADERS, phone_rows)
        print(f"  - {phone_path.name}: {len(phone_rows)} rows")

    if "time_management" in args.datasets:
        time_path = out_dir / "time_management.csv"
        write_csv(time_path, TIME_HEADERS, time_rows)
        print(f"  - {time_path.name}: {len(time_rows)} rows")


if __name__ == "__main__":
    main()