environment = "prod"
aws_region  = "us-east-1"
vpc_cidr    = "10.20.0.0/16"
subnets = {
  public_a = {
    cidr_block        = "10.20.0.0/24"
    availability_zone = "us-east-1a"
    tier              = "public"
  }
  public_b = {
    cidr_block        = "10.20.1.0/24"
    availability_zone = "us-east-1b"
    tier              = "public"
  }
  app_a = {
    cidr_block        = "10.20.16.0/20"
    availability_zone = "us-east-1a"
    tier              = "app"
  }
  app_b = {
    cidr_block        = "10.20.32.0/20"
    availability_zone = "us-east-1b"
    tier              = "app"
  }
}
