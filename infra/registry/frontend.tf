variable "enable_frontend_publisher" {
  type    = bool
  default = false
  validation {
    condition     = !var.enable_frontend_publisher || var.publisher != null
    error_message = "Verify the account and immutable GitHub identity before enabling the frontend role."
  }
}

resource "aws_iam_role" "frontend_publisher" {
  count = var.enable_frontend_publisher && var.publisher != null ? 1 : 0
  name  = "${var.name}-frontend-publisher"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow", Principal = { Federated = data.aws_iam_openid_connect_provider.github[0].arn },
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "${local.github_issuer}:aud" = "sts.amazonaws.com"
        "${local.github_issuer}:sub" = "repo:harshitgpt01@${var.publisher.owner_id}/cloudpixels@${var.publisher.repo_id}:environment:cloudpixels-frontend"
      } }
    }]
  })
  lifecycle {
    precondition {
      condition     = data.aws_caller_identity.publisher[0].account_id == var.publisher.account_id && contains(data.aws_iam_openid_connect_provider.github[0].client_id_list, "sts.amazonaws.com")
      error_message = "Verify the owner account and OIDC audience."
    }
  }
}
resource "aws_iam_role_policy" "frontend_publisher" {
  count = var.enable_frontend_publisher && var.publisher != null ? 1 : 0
  name  = "publish-ui"
  role  = aws_iam_role.frontend_publisher[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetBucketVersioning", "s3:GetBucketPublicAccessBlock"], Resource = "arn:aws:s3:::${var.name}-ui" },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "arn:aws:s3:::${var.name}-ui/index.html" },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "arn:aws:s3:::${var.name}-ui/assets/*" }
  ] })
}
