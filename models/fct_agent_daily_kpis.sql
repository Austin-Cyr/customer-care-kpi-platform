CREATE OR REPLACE TABLE DEV_CARE_KPI_DB.MARTS.FCT_AGENT_DAILY_KPIS
    COMMENT = 'Daily agent-level phone and time management KPIs at the (kpi_date, agent_name, team_name) grain.'
AS
WITH phone_daily AS (
    SELECT
        call_date AS kpi_date,
        agent_name,
        team_name,
        COUNT(call_id) AS phone_calls_count,
        COUNT_IF(is_answered) AS answered_calls_count,
        COUNT_IF(is_refused_or_unanswered) AS refused_or_unanswered_calls_count,
        SUM(call_duration_seconds) AS total_call_duration_seconds,
        SUM(wait_time_seconds) AS total_wait_time_seconds,
        MAX(call_duration_seconds) AS max_call_length_seconds,
        AVG(call_duration_seconds) AS avg_call_length_seconds
    FROM DEV_CARE_KPI_DB.STAGING.STG_PHONE_STATS
    GROUP BY 1, 2, 3
),
time_daily AS (
    SELECT
        work_date AS kpi_date,
        agent_name,
        team_name,
        SUM(minutes_worked) AS minutes_worked,
        SUM(hours_worked) AS hours_worked
    FROM DEV_CARE_KPI_DB.STAGING.STG_TIME_MANAGEMENT
    GROUP BY 1, 2, 3
)
SELECT
    COALESCE(p.kpi_date, t.kpi_date) AS kpi_date,
    COALESCE(p.agent_name, t.agent_name) AS agent_name,
    COALESCE(p.team_name, t.team_name) AS team_name,
    COALESCE(t.minutes_worked, 0) AS minutes_worked,
    COALESCE(t.hours_worked, 0) AS hours_worked,
    COALESCE(p.phone_calls_count, 0) AS phone_calls_count,
    COALESCE(p.answered_calls_count, 0) AS answered_calls_count,
    COALESCE(p.refused_or_unanswered_calls_count, 0) AS refused_or_unanswered_calls_count,
    COALESCE(p.total_call_duration_seconds, 0) AS total_call_duration_seconds,
    COALESCE(p.total_wait_time_seconds, 0) AS total_wait_time_seconds,
    p.max_call_length_seconds,
    p.avg_call_length_seconds,
    CURRENT_TIMESTAMP() AS dbt_or_model_updated_at
FROM phone_daily p
FULL OUTER JOIN time_daily t
    ON p.kpi_date = t.kpi_date
   AND p.agent_name = t.agent_name
   AND p.team_name = t.team_name;