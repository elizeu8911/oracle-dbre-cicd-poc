variable "aws_region" {
  description = "AWS region for deploying the POC resources"
  type        = string
  default     = "us-east-1"
}

variable "s3_bucket_name" {
  description = "Globally unique S3 bucket name to store the Oracle baseline SQL script"
  type        = string
  default     = "cicd-poc-elizeu"
}

variable "dump_file_name" {
  description = "Filename of the baseline SQL script inside the S3 bucket"
  type        = string
  default     = "baseline_data.sql"
}

variable "db_identifier" {
  description = "RDS instance identifier"
  type        = string
  default     = "dbre-poc-oracle-se2"
}

variable "db_instance_class" {
  description = "Smallest supported RDS Oracle SE2 License Included instance class in target region"
  type        = string
  default     = "db.t3.small"
}

variable "db_username" {
  description = "Master username for RDS Oracle"
  type        = string
  default     = "dbadmin"
}

variable "db_password" {
  description = "Master password for RDS Oracle (pass via TF_VAR_db_password or terraform.tfvars)"
  type        = string
  sensitive   = true
}

variable "allowed_cidr_blocks" {
  description = "CIDR blocks allowed to reach Oracle TCP 1521 (Note: GitHub Actions standard runners require 0.0.0.0/0 or dynamic IP whitelisting for ephemeral POCs)"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}