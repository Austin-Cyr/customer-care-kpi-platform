SELECT
    kpi_date,
    team_name,
    ROUND(
        SUM(phone_calls_count)::FLOAT / NULLIF(SUM(minutes_worked) / 60.0, 0),
        2
    ) AS calls_per_worked_hour
FROM DEV_CARE_KPI_DB.MARTS.FCT_AGENT_DAILY_KPIS
GROUP BY 1, 2
ORDER BY kpi_date, team_name;