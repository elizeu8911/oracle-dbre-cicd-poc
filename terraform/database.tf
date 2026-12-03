resource "aws_db_instance" "oracle_poc" {
  identifier             = var.db_identifier
  engine                 = "oracle-se2"
  engine_version         = "19"
  license_model          = "license-included"
  instance_class         = var.db_instance_class
  allocated_storage      = 20
  storage_type           = "gp3"
  db_name                = "ORCL"
  username               = var.db_username
  password               = var.db_password
  port                   = 1521

  multi_az               = false
  publicly_accessible    = true # Enabled strictly for ephemeral GitHub-hosted runner POC
  db_subnet_group_name   = aws_db_subnet_group.oracle_subnets.name
  vpc_security_group_ids = [aws_security_group.oracle_sg.id]

  backup_retention_period = 0
  skip_final_snapshot     = true
  deletion_protection     = false
  apply_immediately       = true

  tags = {
    Name = var.db_identifier
  }
}