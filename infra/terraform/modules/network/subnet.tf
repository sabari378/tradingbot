resource "aws_subnet" "nirv_subnet" {
  for_each = var.subnet
  vpc_id                  = aws_vpc.nirv_vpc.id
  cidr_block              = each.value.cidr_block
  availability_zone       = each.value.availability_zone
  map_public_ip_on_launch = false
  tags = {
    Name        = "nirv-${var.environment}-${each.key}"
    Project     = "Nirv_bot"
    Environment = var.environment
  }
}