resource "aws_s3_bucket" "baseline_bucket" {
  bucket        = var.s3_bucket_name
  force_destroy = true # Enables clean 'terraform destroy' after demos

  tags = {
    Name = var.s3_bucket_name
  }
}

resource "aws_s3_bucket_public_access_block" "baseline_bucket_block" {
  bucket = aws_s3_bucket.baseline_bucket.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "baseline_bucket_sse" {
  bucket = aws_s3_bucket.baseline_bucket.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}