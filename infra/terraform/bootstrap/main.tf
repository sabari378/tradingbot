data "aws_caller_identity" "current" {}

locals {
  state_bucket_name = "${var.project_name}-terraform-state-${data.aws_caller_identity.current.account_id}-${var.aws_region}"

  lock_table_name = "${var.project_name}-terraform-lock"
}