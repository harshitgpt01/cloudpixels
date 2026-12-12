data "aws_availability_zones" "available" {
  state = "available"
  filter {
    name   = "zone-type"
    values = ["availability-zone"]
  }
}

resource "aws_vpc" "worker" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_hostnames = true
  tags                 = { Name = var.name }
}

resource "aws_internet_gateway" "worker" {
  vpc_id = aws_vpc.worker.id
}

resource "aws_subnet" "public" {
  count                   = 2
  vpc_id                  = aws_vpc.worker.id
  availability_zone       = sort(data.aws_availability_zones.available.names)[count.index]
  cidr_block              = cidrsubnet(aws_vpc.worker.cidr_block, 8, count.index)
  map_public_ip_on_launch = false
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.worker.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.worker.id
  }
}

resource "aws_route_table_association" "public" {
  count          = 2
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_security_group" "worker" {
  name        = "${var.name}-worker"
  vpc_id      = aws_vpc.worker.id
  description = "Outbound HTTPS for AWS APIs and image pulls"
  ingress     = []
  egress {
    protocol    = "tcp"
    from_port   = 443
    to_port     = 443
    cidr_blocks = ["0.0.0.0/0"]
  }
}
