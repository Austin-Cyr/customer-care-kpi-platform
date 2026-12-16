SELECT
    agent_name,
    team_name,
    SUM(minutes_worked) / 60.0 AS total_hours_worked,
    SUM(phone_calls_count) AS total_calls,
    SUM(answered_calls_count) AS answered_calls,
    ROUND(
        SUM(total_call_duration_seconds) / NULLIF(SUM(phone_calls_count), 0),
        1
    ) AS weighted_avg_call_length_seconds
FROM DEV_CARE_KPI_DB.MARTS.FCT_AGENT_DAILY_KPIS
GROUP BY 1, 2
ORDER BY total_calls DESC;