output "rds_address" {
  description = "RDS Oracle hostname (use for GitHub Secret DB_HOST)"
  value       = aws_db_instance.oracle_poc.address
}

output "rds_port" {
  description = "RDS Oracle port (use for GitHub Secret DB_PORT)"
  value       = aws_db_instance.oracle_poc.port
}

output "rds_service_name" {
  description = "Oracle database service/SID name (use for GitHub Secret DB_SERVICE_NAME)"
  value       = aws_db_instance.oracle_poc.db_name
}

output "s3_bucket_name" {
  description = "S3 bucket storing the baseline schema script"
  value       = aws_s3_bucket.baseline_bucket.bucket
}