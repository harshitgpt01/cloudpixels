locals {
  retention = { inputs = 1, outputs = 7 }
}

variable "browser_origin" {
  description = "Exact HTTPS Mumbai API Gateway or CloudFront origin for the UI, or null to leave browser CORS disabled."
  type        = string
  default     = null
  validation {
    condition     = var.browser_origin == null ? true : can(regex("^https://([a-z0-9]+\\.cloudfront\\.net|[a-z0-9]+\\.execute-api\\.ap-south-1\\.amazonaws\\.com)$", var.browser_origin))
    error_message = "Use the exact HTTPS Mumbai API Gateway or CloudFront origin without a path or trailing slash."
  }
}

resource "aws_s3_bucket_cors_configuration" "browser" {
  for_each = var.browser_origin == null ? {} : aws_s3_bucket.images
  bucket   = each.value.id

  cors_rule {
    allowed_origins = [var.browser_origin]
    allowed_methods = each.key == "inputs" ? ["PUT"] : ["GET", "HEAD"]
    allowed_headers = each.key == "inputs" ? ["content-type", "if-none-match"] : []
    max_age_seconds = 300
  }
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
  attribute {
    name = "library_owner"
    type = "S"
  }
  attribute {
    name = "library_sort"
    type = "S"
  }
  global_secondary_index {
    name            = "owner-created"
    hash_key        = "library_owner"
    range_key       = "library_sort"
    projection_type = "ALL"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}
