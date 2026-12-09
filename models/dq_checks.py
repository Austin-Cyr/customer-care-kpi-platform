from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class DQCheckResult:
    table_name: str
    check_name: str
    severity: str  # "CRITICAL" or "WARNING"
    failed_count: int
    passed: bool
    details: str


def _fetch_single_row(cur, sql: str, params: tuple) -> tuple:
    cur.execute(sql, params)
    row = cur.fetchone()
    if row is None:
        raise RuntimeError(f"Check query returned no row: {sql}")
    return row


def check_phone_stats_batch(cur, batch_date: str) -> list[DQCheckResult]:
    table_name = "DEV_CARE_KPI_DB.RAW.PHONE_STATS"
    sql = f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(*) - COUNT(DISTINCT call_id) AS duplicate_call_ids,
            COUNT_IF(
                call_id IS NULL
                OR agent_name IS NULL
                OR team_name IS NULL
                OR call_date IS NULL
                OR call_direction IS NULL
                OR call_outcome IS NULL
                OR is_refused_or_unanswered IS NULL
                OR batch_date IS NULL
            ) AS null_required_cols,
            COUNT_IF(call_duration_seconds < 0 OR wait_time_seconds < 0) AS negative_durations,
            COUNT_IF(call_direction NOT IN ('INBOUND', 'OUTBOUND')) AS invalid_directions,
            COUNT_IF(
                call_outcome NOT IN ('ANSWERED', 'REFUSED', 'NO_ANSWER', 'ABANDONED')
            ) AS invalid_outcomes,
            COUNT_IF(team_name NOT IN ('DOCUMENTATION', 'CARGO', 'INCIDENT')) AS invalid_teams,
            COUNT_IF(
                (call_outcome = 'ANSWERED' AND is_refused_or_unanswered = TRUE)
                OR (
                    call_outcome IN ('REFUSED', 'NO_ANSWER')
                    AND (is_refused_or_unanswered = FALSE OR call_duration_seconds <> 0)
                )
            ) AS inconsistent_outcome_flags
        FROM {table_name}
        WHERE batch_date = %s::DATE
    """
    (
        total_rows,
        duplicate_call_ids,
        null_required_cols,
        negative_durations,
        invalid_directions,
        invalid_outcomes,
        invalid_teams,
        inconsistent_outcome_flags,
    ) = _fetch_single_row(cur, sql, (batch_date,))

    has_rows = int(total_rows) > 0
    return [
        DQCheckResult(
            table_name=table_name,
            check_name="non_empty_batch",
            severity="CRITICAL",
            failed_count=0 if has_rows else 1,
            passed=has_rows,
            details=f"total_rows={total_rows} for batch_date={batch_date}",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="null_required_cols",
            severity="CRITICAL",
            failed_count=int(null_required_cols),
            passed=int(null_required_cols) == 0,
            details="Required fields must not be NULL",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="valid_enums_and_teams",
            severity="CRITICAL",
            failed_count=int(invalid_directions) + int(invalid_outcomes) + int(invalid_teams),
            passed=(int(invalid_directions) + int(invalid_outcomes) + int(invalid_teams)) == 0,
            details=(
                f"invalid_directions={invalid_directions}, "
                f"invalid_outcomes={invalid_outcomes}, invalid_teams={invalid_teams}"
            ),
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="unique_call_id",
            severity="WARNING",
            failed_count=int(duplicate_call_ids),
            passed=int(duplicate_call_ids) == 0,
            details="Duplicate call_id rows in batch",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="non_negative_durations",
            severity="WARNING",
            failed_count=int(negative_durations),
            passed=int(negative_durations) == 0,
            details="Negative call_duration_seconds or wait_time_seconds",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="consistent_outcome_flags",
            severity="WARNING",
            failed_count=int(inconsistent_outcome_flags),
            passed=int(inconsistent_outcome_flags) == 0,
            details="Mismatched call_outcome, duration, or is_refused_or_unanswered",
        ),
    ]


def check_time_management_batch(cur, batch_date: str) -> list[DQCheckResult]:
    table_name = "DEV_CARE_KPI_DB.RAW.TIME_MANAGEMENT"
    sql = f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(*) - COUNT(DISTINCT agent_name || '|' || work_date::STRING) AS duplicate_agent_days,
            COUNT_IF(
                agent_name IS NULL
                OR team_name IS NULL
                OR work_date IS NULL
                OR minutes_worked IS NULL
                OR batch_date IS NULL
            ) AS null_required_cols,
            COUNT_IF(minutes_worked < 0 OR minutes_worked > 1440) AS out_of_range_minutes,
            COUNT_IF(team_name NOT IN ('DOCUMENTATION', 'CARGO', 'INCIDENT')) AS invalid_teams
        FROM {table_name}
        WHERE batch_date = %s::DATE
    """
    (
        total_rows,
        duplicate_agent_days,
        null_required_cols,
        out_of_range_minutes,
        invalid_teams,
    ) = _fetch_single_row(cur, sql, (batch_date,))

    has_rows = int(total_rows) > 0
    return [
        DQCheckResult(
            table_name=table_name,
            check_name="non_empty_batch",
            severity="CRITICAL",
            failed_count=0 if has_rows else 1,
            passed=has_rows,
            details=f"total_rows={total_rows} for batch_date={batch_date}",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="null_required_cols",
            severity="CRITICAL",
            failed_count=int(null_required_cols),
            passed=int(null_required_cols) == 0,
            details="Required fields must not be NULL",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="valid_teams",
            severity="CRITICAL",
            failed_count=int(invalid_teams),
            passed=int(invalid_teams) == 0,
            details=f"invalid_teams={invalid_teams}",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="unique_agent_work_date",
            severity="WARNING",
            failed_count=int(duplicate_agent_days),
            passed=int(duplicate_agent_days) == 0,
            details="Duplicate (agent_name, work_date) records in batch",
        ),
        DQCheckResult(
            table_name=table_name,
            check_name="valid_minutes_worked_range",
            severity="WARNING",
            failed_count=int(out_of_range_minutes),
            passed=int(out_of_range_minutes) == 0,
            details="minutes_worked outside (0, 1440]",
        ),
    ]


def run_raw_dq_checks(
    cur,
    batch_date: str,
    datasets: Sequence[str] = ("phone_stats", "time_management"),
    strict: bool = False,
) -> list[DQCheckResult]:
    results: list[DQCheckResult] = []

    for dataset in datasets:
        if dataset == "phone_stats":
            results.extend(check_phone_stats_batch(cur, batch_date))
        elif dataset == "time_management":
            results.extend(check_time_management_batch(cur, batch_date))
        else:
            raise ValueError(f"Unsupported dataset for DQ checks: {dataset}")

    for res in results:
        status = "PASS" if res.passed else res.severity
        print(
            f"[DQ][{status}] {res.table_name}.{res.check_name}: "
            f"failed_count={res.failed_count} ({res.details})"
        )

    critical_failures = [r for r in results if r.severity == "CRITICAL" and not r.passed]
    warning_failures = [r for r in results if r.severity == "WARNING" and not r.passed]

    if critical_failures:
        summary = "; ".join(
            f"{r.table_name}.{r.check_name} ({r.details})" for r in critical_failures
        )
        raise RuntimeError(f"Critical DQ check failed for batch_date={batch_date}: {summary}")

    if strict and warning_failures:
        summary = "; ".join(
            f"{r.table_name}.{r.check_name} ({r.details})" for r in warning_failures
        )
        raise RuntimeError(f"Strict DQ check failed on warnings for batch_date={batch_date}: {summary}")

    return results