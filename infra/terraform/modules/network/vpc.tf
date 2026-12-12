resource "aws_vpc" "nirv_vpc" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags = {
    Name        = "nirv-vpc"
    Project     = "Nirv_bot"
    Environment = var.environment
  }
}