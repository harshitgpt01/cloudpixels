variable "enable_api_deployer" {
  type    = bool
  default = false
  validation {
    condition     = !var.enable_api_deployer || var.publisher != null
    error_message = "Verify the account and immutable GitHub identity before enabling the API role."
  }
}

resource "aws_iam_role" "api_deployer" {
  count = var.enable_api_deployer && var.publisher != null ? 1 : 0
  name  = "${var.name}-api-deployer"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{
    Effect = "Allow", Principal = { Federated = data.aws_iam_openid_connect_provider.github[0].arn }, Action = "sts:AssumeRoleWithWebIdentity",
    Condition = { StringEquals = {
      "${local.github_issuer}:aud" = "sts.amazonaws.com"
      "${local.github_issuer}:sub" = "repo:harshitgpt01@${var.publisher.owner_id}/cloudpixels@${var.publisher.repo_id}:environment:cloudpixels-api"
    } }
  }] })
  lifecycle {
    precondition {
      condition     = data.aws_caller_identity.publisher[0].account_id == var.publisher.account_id && contains(data.aws_iam_openid_connect_provider.github[0].client_id_list, "sts.amazonaws.com")
      error_message = "Verify the owner account and OIDC audience."
    }
  }
}
resource "aws_iam_role_policy" "api_deployer" {
  count = var.enable_api_deployer && var.publisher != null ? 1 : 0
  name  = "update-api-code"
  role  = aws_iam_role.api_deployer[0].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:ListBucket"], Resource = "arn:aws:s3:::${var.name}-state", Condition = { StringLike = { "s3:prefix" = ["app/*", "env:/*"] } } },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = "arn:aws:s3:::${var.name}-state/app/terraform.tfstate" },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "arn:aws:s3:::${var.name}-state/app/terraform.tfstate.tflock" },
    { Effect = "Allow", Action = ["lambda:UpdateFunctionCode"], Resource = "arn:aws:lambda:ap-south-1:${var.publisher.account_id}:function:${var.name}-api" },
    { Effect = "Allow", Action = ["lambda:GetFunction", "lambda:GetFunctionConfiguration", "lambda:GetPolicy", "lambda:ListTags", "iam:GetRole", "iam:GetRolePolicy", "iam:ListRoleTags", "logs:DescribeLogGroups", "logs:ListTagsForResource", "cognito-idp:DescribeUserPool", "cognito-idp:DescribeUserPoolClient", "cognito-idp:DescribeUserPoolDomain", "cognito-idp:ListTagsForResource", "apigateway:GET", "cloudfront:GetOriginAccessControl", "s3:GetBucketPublicAccessBlock", "s3:GetBucketVersioning", "s3:GetBucketOwnershipControls", "s3:GetBucketPolicy", "s3:GetEncryptionConfiguration", "s3:GetBucketLocation", "s3:GetBucketTagging"], Resource = "*" }
  ] })
}
