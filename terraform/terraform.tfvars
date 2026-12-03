aws_region          = "us-east-1"
s3_bucket_name      = "cicd-poc-elizeu"
dump_file_name      = "baseline_dump.sql"
db_identifier       = "dbre-poc-oracle-se2"
db_instance_class   = "db.t3.small" # Or db.m5.large if db.t3.small is unavailable in your region
db_username         = "dbadmin"
db_password         = "PocOracleCiCd143!"
allowed_cidr_blocks = ["0.0.0.0/0"]