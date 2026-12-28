output "vpc_id" {
  description = "ID of the Nirv VPC"
  value       = aws_vpc.nirv_vpc.id
}
output "public_subnet_ids" {
  description = "List of public subnet IDs"

  value = [
    for key, subnet in aws_subnet.nirv_subnet :
    subnet.id if var.subnet[key].tier == "public"
  ]
}
output "private_subnet_ids" {
  description = "List of private subnet IDs"

  value = [
    for key, subnet in aws_subnet.nirv_subnet :
    subnet.id if var.subnet[key].tier == "app"
  ]
}
