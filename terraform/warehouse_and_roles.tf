resource "snowflake_warehouse" "care_kpi_wh" {
  name           = "${var.env_prefix}_CARE_KPI_WH"
  warehouse_size = "XSMALL"
  auto_suspend   = 60
  auto_resume    = true
  comment        = "Cost-conscious warehouse for Care KPI batch loads and dbt"
}

resource "snowflake_account_role" "care_kpi_transform_role" {
  name    = "${var.env_prefix}_${var.dbt_role_name}"
  comment = "Role for loading RAW data and running dbt transformations"
}

resource "snowflake_grant_privileges_to_account_role" "wh_usage" {
  account_role_name = snowflake_account_role.care_kpi_transform_role.name
  privileges        = ["USAGE", "OPERATE"]
  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.care_kpi_wh.name
  }
}