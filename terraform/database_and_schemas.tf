resource "snowflake_database" "care_kpi_db" {
  name    = "${var.env_prefix}_CARE_KPI_DB"
  comment = "Database for front-line and customer care KPIs"
}

locals {
  schemas = ["RAW", "STAGING", "MARTS", "AUDIT"]
}

resource "snowflake_schema" "layers" {
  for_each = toset(local.schemas)

  database = snowflake_database.care_kpi_db.name
  name     = each.value
  comment  = "${each.value} layer for ${snowflake_database.care_kpi_db.name}"
}

resource "snowflake_grant_privileges_to_account_role" "db_usage" {
  account_role_name = snowflake_account_role.care_kpi_transform_role.name
  privileges        = ["USAGE"]
  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.care_kpi_db.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "schema_usage" {
  for_each = snowflake_schema.layers

  account_role_name = snowflake_account_role.care_kpi_transform_role.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW", "CREATE STAGE", "CREATE FILE FORMAT"]
  on_schema {
    schema_name = "\"${snowflake_database.care_kpi_db.name}\".\"${each.value.name}\""
  }
}