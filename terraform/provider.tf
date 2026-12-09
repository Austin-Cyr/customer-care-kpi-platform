provider "snowflake" {
  organization_name = var.snowflake_organization_name
  account_name      = var.snowflake_account_name
  user              = var.snowflake_user
  role              = var.snowflake_admin_role
  authenticator     = var.snowflake_authenticator
  private_key       = var.snowflake_private_key
}