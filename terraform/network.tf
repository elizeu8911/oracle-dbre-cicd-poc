data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "poc_vpc" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = "dbre-poc-vpc"
  }
}

resource "aws_internet_gateway" "poc_igw" {
  vpc_id = aws_vpc.poc_vpc.id

  tags = {
    Name = "dbre-poc-igw"
  }
}

# RDS requires a DB Subnet Group spanning at least 2 AZs even for Single-AZ deployments
resource "aws_subnet" "public_a" {
  vpc_id                  = aws_vpc.poc_vpc.id
  cidr_block              = "10.20.1.0/24"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true

  tags = {
    Name = "dbre-poc-public-a"
  }
}

resource "aws_subnet" "public_b" {
  vpc_id                  = aws_vpc.poc_vpc.id
  cidr_block              = "10.20.2.0/24"
  availability_zone       = data.aws_availability_zones.available.names[1]
  map_public_ip_on_launch = true

  tags = {
    Name = "dbre-poc-public-b"
  }
}

resource "aws_subnet" "private_a" {
  vpc_id            = aws_vpc.poc_vpc.id
  cidr_block        = "10.20.11.0/24"
  availability_zone = data.aws_availability_zones.available.names[0]

  tags = {
    Name = "dbre-poc-private-a"
  }
}

resource "aws_route_table" "public_rt" {
  vpc_id = aws_vpc.poc_vpc.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.poc_igw.id
  }

  tags = {
    Name = "dbre-poc-public-rt"
  }
}

resource "aws_route_table_association" "public_a_assoc" {
  subnet_id      = aws_subnet.public_a.id
  route_table_id = aws_route_table.public_rt.id
}

resource "aws_route_table_association" "public_b_assoc" {
  subnet_id      = aws_subnet.public_b.id
  route_table_id = aws_route_table.public_rt.id
}

resource "aws_db_subnet_group" "oracle_subnets" {
  name       = "dbre-poc-oracle-subnet-group"
  subnet_ids = [aws_subnet.public_a.id, aws_subnet.public_b.id]

  tags = {
    Name = "dbre-poc-oracle-subnet-group"
  }
}

resource "aws_security_group" "oracle_sg" {
  name        = "dbre-poc-oracle-sg"
  description = "Allow Oracle SQL*Net TCP 1521 inbound from allowed CIDRs"
  vpc_id      = aws_vpc.poc_vpc.id

  ingress {
    description = "Oracle Listener TCP 1521"
    from_port   = 1521
    to_port     = 1521
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidr_blocks
  }

  egress {
    description = "Allow all outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "dbre-poc-oracle-sg"
  }
}