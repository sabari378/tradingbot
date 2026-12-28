variable "aws_region" {
  description = "AWS region for shared infrastructure"
  type        = string
}

variable "project_name" {
  description = "Project name"
  type        = string
}

variable "enable_dynamodb_locking" {
  description = "Create legacy DynamoDB locking table"
  type        = bool
  default     = true
}

variable "environment" {
  description = "Environment name"
  type        = string
}