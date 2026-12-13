# Optional initial bucket configuration only. State migration uses separate permissions.
variable "bootstrap" {
  type = object({
    name      = string
    starts_at = string
  })
  default = null
  validation {
    condition = var.bootstrap == null ? true : (
      can(regex("^cloudpixels-[a-z0-9]{3,32}$", var.bootstrap.name)) &&
      can(timeadd(var.bootstrap.starts_at, "1h"))
    )
    error_message = "Use a CloudPixels prefix and an explicit RFC3339 start time."
  }
}

locals {
  bootstrap_count = var.bootstrap == null ? 0 : 1
  bootstrap_window = var.bootstrap == null ? {} : {
    DateGreaterThanEquals = { "aws:CurrentTime" = var.bootstrap.starts_at }
    DateLessThan          = { "aws:CurrentTime" = timeadd(var.bootstrap.starts_at, "1h") }
  }
  bucket_arn = var.bootstrap == null ? "" : "arn:aws:s3:::${var.bootstrap.name}-state"
}

resource "aws_iam_role" "bootstrap" {
  count                = local.bootstrap_count
  name                 = "${var.bootstrap.name}-bootstrap"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { AWS = aws_iam_user.operator.arn }
      Condition = local.bootstrap_window
    }]
  })
}

resource "aws_iam_role_policy" "bootstrap" {
  count = local.bootstrap_count
  role  = aws_iam_role.bootstrap[0].id
  name  = "configure-state-bucket"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:CreateBucket"]
        Resource = local.bucket_arn
        Condition = merge(local.bootstrap_window, {
          StringEquals = { "s3:LocationConstraint" = "ap-south-1", "aws:RequestedRegion" = "ap-south-1" }
        })
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket", "s3:GetBucketLocation", "s3:GetBucketTagging",
          "s3:GetBucketAcl", "s3:GetBucketCORS", "s3:GetBucketWebsite",
          "s3:GetBucketLogging", "s3:GetBucketRequestPayment", "s3:GetBucketObjectLockConfiguration",
          "s3:GetLifecycleConfiguration", "s3:GetAccelerateConfiguration", "s3:GetReplicationConfiguration",
          "s3:GetBucketPublicAccessBlock", "s3:PutBucketPublicAccessBlock",
          "s3:GetBucketVersioning", "s3:PutBucketVersioning",
          "s3:GetEncryptionConfiguration", "s3:PutEncryptionConfiguration",
          "s3:GetBucketPolicy", "s3:PutBucketPolicy"
        ]
        Resource = local.bucket_arn
        Condition = merge(local.bootstrap_window, {
          StringEquals = { "s3:ResourceAccount" = var.approved_account, "aws:RequestedRegion" = "ap-south-1" }
        })
      }
    ]
  })
}
