CREATE OR REPLACE TABLE DEV_CARE_KPI_DB.MARTS.FCT_TEAM_DAILY_KPIS
    COMMENT = 'Daily team-level rolled-up care KPIs at the (kpi_date, team_name) grain.'
AS
SELECT
    kpi_date,
    team_name,
    COUNT(DISTINCT agent_name) AS active_agents_count,
    SUM(minutes_worked) AS total_minutes_worked,
    SUM(hours_worked) AS total_hours_worked,
    SUM(phone_calls_count) AS total_phone_calls_count,
    SUM(answered_calls_count) AS total_answered_calls_count,
    SUM(refused_or_unanswered_calls_count) AS total_refused_or_unanswered_calls_count,
    SUM(total_call_duration_seconds) AS total_call_duration_seconds,
    SUM(total_wait_time_seconds) AS total_wait_time_seconds,
    MAX(max_call_length_seconds) AS max_call_length_seconds,
    CASE
        WHEN SUM(phone_calls_count) > 0
        THEN SUM(total_call_duration_seconds)::FLOAT / SUM(phone_calls_count)
    END AS weighted_avg_call_length_seconds,
    CASE
        WHEN SUM(minutes_worked) > 0
        THEN SUM(phone_calls_count)::FLOAT / (SUM(minutes_worked) / 60.0)
    END AS calls_per_worked_hour
FROM DEV_CARE_KPI_DB.MARTS.FCT_AGENT_DAILY_KPIS
GROUP BY 1, 2;