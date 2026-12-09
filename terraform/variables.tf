variable "snowflake_organization_name" {
  type        = string
  description = "Snowflake organization name (e.g., ABCDEFG)"
}

variable "snowflake_account_name" {
  type        = string
  description = "Snowflake account name within the organization (e.g., XY12345)"
}

variable "snowflake_user" {
  type        = string
  description = "Snowflake service or admin user for Terraform"
}

variable "snowflake_admin_role" {
  type        = string
  description = "Role used by Terraform to provision objects (e.g., SYSADMIN or ACCOUNTADMIN)"
  default     = "SYSADMIN"
}

variable "snowflake_authenticator" {
  type        = string
  description = "Snowflake authenticator (e.g., SNOWFLAKE_JWT)"
  default     = "SNOWFLAKE_JWT"
}

variable "snowflake_private_key" {
  type        = string
  description = "PEM-formatted RSA private key for JWT authentication"
  sensitive   = true
  default     = ""
}

variable "env_prefix" {
  type        = string
  description = "Environment prefix for objects (e.g., DEV)"
  default     = "DEV"
}

variable "dbt_role_name" {
  type        = string
  description = "Role granted to dbt / pipeline runner"
  default     = "CARE_KPI_TRANSFORM_ROLE"
}