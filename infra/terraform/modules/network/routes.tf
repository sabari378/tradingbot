resource "aws_internet_gateway" "nirv_igw" {
  vpc_id = aws_vpc.nirv_vpc.id
  tags = {
    Name        = "nirv-igw"
    Project     = "Nirv_bot"
    Environment = var.environment
  }
}
resource "aws_route_table" "nirv_public_rt" {
  vpc_id = aws_vpc.nirv_vpc.id
    tags = {
    Name        = "nirv-public-rt" 
    }
}
resource "aws_route" "nirv_public_route" {
  route_table_id         = aws_route_table.nirv_public_rt.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.nirv_igw.id
}
resource "aws_route_table_association" "nirv_public_rt_assoc" {
  for_each = {
    for key, subnet in var.subnet :
    key => subnet if subnet.tier == "public"
  }

  subnet_id      = aws_subnet.nirv_subnet[each.key].id
  route_table_id = aws_route_table.nirv_public_rt.id
}

resource "aws_route_table" "nirv_private_rt" {
  vpc_id = aws_vpc.nirv_vpc.id

  tags = {
    Name = "nirv-private-rt"
  }
}

resource "aws_route_table_association" "nirv_private_rt_assoc" {
  for_each = {
    for key, subnet in var.subnet :
    key => subnet if subnet.tier == "app"
  }

  subnet_id      = aws_subnet.nirv_subnet[each.key].id
  route_table_id = aws_route_table.nirv_private_rt.id
}
