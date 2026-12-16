SELECT
    TRIM(agent_name) AS agent_name,
    UPPER(TRIM(team_name)) AS team_name,
    work_date,
    minutes_worked,
    ROUND(minutes_worked / 60.0, 2) AS hours_worked,
    batch_date,
    created_at,
    source_file_name,
    loaded_at
FROM {{ source('raw', 'time_management') }}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY TRIM(agent_name), UPPER(TRIM(team_name)), work_date
    ORDER BY created_at DESC NULLS LAST, loaded_at DESC NULLS LAST
) = 1