resource "aws_s3_bucket" "ansible_ssm_stage" {
  bucket        = "rentscope-ansible-ssm-977989888038-eun1"
  force_destroy = true

  tags = {
    Name        = "rentscope-ansible-ssm-stage"
    Terraform   = "true"
    Environment = "dev"
  }
}

resource "aws_s3_bucket_public_access_block" "ansible_ssm_stage" {
  bucket = aws_s3_bucket.ansible_ssm_stage.id

  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "ansible_ssm_stage" {
  bucket = aws_s3_bucket.ansible_ssm_stage.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

