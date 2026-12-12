locals {
  retention = { inputs = 1, outputs = 7 }
}

resource "aws_s3_bucket" "images" {
  for_each = local.retention
  bucket   = "${var.name}-${each.key}"

  lifecycle {
    precondition {
      condition     = data.aws_region.current.region == "ap-south-1"
      error_message = "Only Mumbai is in scope."
    }
  }
}

resource "aws_s3_bucket_public_access_block" "images" {
  for_each                = aws_s3_bucket.images
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "images" {
  for_each = aws_s3_bucket.images
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "images" {
  for_each = aws_s3_bucket.images
  bucket   = each.value.id
  rule {
    id     = "retention"
    status = "Enabled"
    filter {}
    expiration {
      days = local.retention[each.key]
    }
  }
}

resource "aws_dynamodb_table" "jobs" {
  name         = "${var.name}-jobs"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "job_id"
  attribute {
    name = "job_id"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}
