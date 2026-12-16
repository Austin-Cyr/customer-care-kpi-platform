SELECT
    SUM(phone_calls_count) AS total_calls,
    SUM(answered_calls_count) AS answered_calls,
    ROUND(SUM(minutes_worked) / 60.0, 1) AS total_hours_worked
FROM DEV_CARE_KPI_DB.MARTS.FCT_AGENT_DAILY_KPIS;