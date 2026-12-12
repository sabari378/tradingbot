variable "aws_region" {
  description = "The AWS region to deploy resources in"
  type        = string
}
variable "environment" {
  description = "Deployment environment"
  type        = string
}
variable "subnets" {
  description = "A map of subnets to create"
  type = map(object({
    cidr_block        = string
    availability_zone = string
    tier              = string
  }))
}