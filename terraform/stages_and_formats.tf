resource "snowflake_file_format_csv" "csv_incoming" {
  database                       = snowflake_database.care_kpi_db.name
  schema                         = snowflake_schema.layers["RAW"].name
  name                           = "CSV_INCOMING_FF"
  field_delimiter                = ","
  skip_header                    = 1
  field_optionally_enclosed_by   = "\""
  null_if                        = ["", "NULL", "null", "None"]
  empty_field_as_null            = true
  error_on_column_count_mismatch = false
  comment                        = "CSV format for daily care KPI batch files"
}

resource "snowflake_stage_internal" "raw_incoming_stage" {
  database    = snowflake_database.care_kpi_db.name
  schema      = snowflake_schema.layers["RAW"].name
  name        = "RAW_INCOMING_STAGE"
  comment     = "Internal stage for uploading daily CSV batches per batch_date"
}