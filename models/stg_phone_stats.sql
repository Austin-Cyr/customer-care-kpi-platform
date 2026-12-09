CREATE OR REPLACE VIEW DEV_CARE_KPI_DB.STAGING.STG_PHONE_STATS
    COMMENT = 'Deduplicated call-level phone statistics standardized from RAW.PHONE_STATS.'
AS
SELECT
    TRIM(call_id) AS call_id,
    TRIM(agent_name) AS agent_name,
    UPPER(TRIM(team_name)) AS team_name,
    call_date,
    UPPER(TRIM(call_direction)) AS call_direction,
    call_duration_seconds,
    ROUND(call_duration_seconds / 60.0, 2) AS call_duration_minutes,
    wait_time_seconds,
    UPPER(TRIM(call_outcome)) AS call_outcome,
    COALESCE(is_refused_or_unanswered, FALSE) AS is_refused_or_unanswered,
    NOT COALESCE(is_refused_or_unanswered, FALSE) AS is_answered,
    batch_date,
    created_at,
    source_file_name,
    loaded_at
FROM DEV_CARE_KPI_DB.RAW.PHONE_STATS
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY call_id
    ORDER BY created_at DESC NULLS LAST, loaded_at DESC NULLS LAST
) = 1;