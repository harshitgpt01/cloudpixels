mock_provider "aws" {}

run "sign_in_only" {
  command = plan
  variables { approved_account = "123456789012" }
  assert {
    condition     = length(aws_iam_role.bootstrap) == 0 && length(aws_iam_role_policy.bootstrap) == 0
    error_message = "Sign-in alone must not grant bucket permissions."
  }
  assert {
    condition     = aws_iam_user.operator.name == "cloudpixels-operator" && !aws_iam_user.operator.force_destroy && aws_iam_user_policy_attachment.signin.user == aws_iam_user.operator.name && aws_iam_user_policy_attachment.signin.policy_arn == "arn:aws:iam::aws:policy/SignInLocalDevelopmentAccess"
    error_message = "Give only the designated operator local sign-in access."
  }
}

run "reject_wildcard" {
  command = plan
  variables { approved_account = "*" }
  expect_failures = [var.approved_account]
}

run "reject_bucket_wildcard" {
  command = plan
  variables {
    approved_account = "123456789012"
    bootstrap        = { name = "cloudpixels-*", starts_at = "2026-12-13T00:00:00Z" }
  }
  expect_failures = [var.bootstrap]
}

run "bounded_bootstrap" {
  command = apply
  variables {
    approved_account = "123456789012"
    bootstrap        = { name = "cloudpixels-demo", starts_at = "2026-12-13T00:00:00Z" }
  }
  override_resource {
    target = aws_iam_user.operator
    values = { arn = "arn:aws:iam::123456789012:user/cloudpixels-operator" }
  }
  assert {
    condition = (
      aws_iam_role.bootstrap[0].max_session_duration == 3600 &&
      one(jsondecode(aws_iam_role.bootstrap[0].assume_role_policy).Statement).Principal == { AWS = "arn:aws:iam::123456789012:user/cloudpixels-operator" } &&
      one(jsondecode(aws_iam_role.bootstrap[0].assume_role_policy).Statement).Condition.DateGreaterThanEquals["aws:CurrentTime"] == "2026-12-13T00:00:00Z" &&
      one(jsondecode(aws_iam_role.bootstrap[0].assume_role_policy).Statement).Condition.DateLessThan["aws:CurrentTime"] == "2026-12-13T01:00:00Z"
    )
    error_message = "Trust only the operator within the approved window."
  }
  assert {
    condition = alltrue([for s in jsondecode(aws_iam_role_policy.bootstrap[0].policy).Statement : (
      s.Resource == "arn:aws:s3:::cloudpixels-demo-state" &&
      s.Condition.StringEquals["aws:RequestedRegion"] == "ap-south-1" &&
      s.Condition.DateGreaterThanEquals["aws:CurrentTime"] == "2026-12-13T00:00:00Z" &&
      s.Condition.DateLessThan["aws:CurrentTime"] == "2026-12-13T01:00:00Z" &&
      (contains(s.Action, "s3:CreateBucket") ? s.Condition.StringEquals["s3:LocationConstraint"] == "ap-south-1" : s.Condition.StringEquals["s3:ResourceAccount"] == "123456789012") &&
      (contains(s.Action, "s3:CreateBucket") ? toset(s.Action) == toset(["s3:CreateBucket"]) : toset(s.Action) == toset([
        "s3:ListBucket", "s3:GetBucketLocation", "s3:GetBucketTagging",
        "s3:GetBucketAcl", "s3:GetBucketCORS", "s3:GetBucketWebsite",
        "s3:GetBucketLogging", "s3:GetBucketRequestPayment", "s3:GetBucketObjectLockConfiguration",
        "s3:GetLifecycleConfiguration", "s3:GetAccelerateConfiguration", "s3:GetReplicationConfiguration",
        "s3:GetBucketPublicAccessBlock", "s3:PutBucketPublicAccessBlock",
        "s3:GetBucketVersioning", "s3:PutBucketVersioning",
        "s3:GetEncryptionConfiguration", "s3:PutEncryptionConfiguration",
        "s3:GetBucketPolicy", "s3:PutBucketPolicy"
      ]))
    )])
    error_message = "Restrict bucket configuration to Mumbai for one hour without object or deletion grants."
  }
}
