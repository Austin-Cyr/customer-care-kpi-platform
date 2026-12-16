SELECT
    kpi_date,
    team_name,
    total_phone_calls_count,
    total_answered_calls_count,
    total_refused_or_unanswered_calls_count
FROM DEV_CARE_KPI_DB.MARTS.FCT_TEAM_DAILY_KPIS
ORDER BY kpi_date, team_name;
