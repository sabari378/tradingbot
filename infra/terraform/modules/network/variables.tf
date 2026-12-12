variable "vpc_cidr" {
  description = "The CIDR block for the VPC"
  type        = string
}
variable "environment" {
  description = "Environment that owns this network"
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging, or prod."
  }
}
variable "subnet" {
  description = "A map of subnets to create"
  type = map(object({
    cidr_block        = string
    availability_zone = string
    tier              = string
  }))
}