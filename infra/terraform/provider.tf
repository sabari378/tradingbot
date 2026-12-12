terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = "Nirv_bot"
      Terraform   = "true"
      Environment = var.environment
    }
  }
}
variable "vpc_cidr" {
  description = "The CIDR block for the VPC"
  type        = string
}