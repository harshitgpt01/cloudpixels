variable "publisher" {
  description = "Leave null until the owner verifies the account, immutable GitHub IDs, environment protections and release approvals."
  type = object({
    account_id = string
    owner_id   = string
    repo_id    = string
  })
  default = null
  validation {
    condition = var.publisher == null ? true : (
      can(regex("^[0-9]{12}$", var.publisher.account_id)) &&
      can(regex("^[1-9][0-9]*$", var.publisher.owner_id)) &&
      can(regex("^[1-9][0-9]*$", var.publisher.repo_id))
    )
    error_message = "Expected a twelve-digit AWS account and numeric GitHub owner and repository IDs."
  }
}

locals {
  publisher_count = var.publisher == null ? 0 : 1
  github_issuer   = "token.actions.githubusercontent.com"
}

data "aws_caller_identity" "publisher" {
  count = local.publisher_count
}

# Reuse the account's approved identity provider. Never create or change it here.
data "aws_iam_openid_connect_provider" "github" {
  count = local.publisher_count
  url   = "https://${local.github_issuer}"
}

resource "aws_iam_role" "publisher" {
  count = local.publisher_count
  name  = "${var.name}-publisher"
  lifecycle {
    precondition {
      condition     = data.aws_caller_identity.publisher[0].account_id == var.publisher.account_id
      error_message = "The publisher account does not match the approved account."
    }
    precondition {
      condition     = data.aws_iam_openid_connect_provider.github[0].arn == "arn:aws:iam::${var.publisher.account_id}:oidc-provider/${local.github_issuer}"
      error_message = "The GitHub issuer must belong to the approved account."
    }
    precondition {
      condition     = contains(data.aws_iam_openid_connect_provider.github[0].client_id_list, "sts.amazonaws.com")
      error_message = "The GitHub identity provider must accept the AWS STS audience."
    }
  }
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github[0].arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${local.github_issuer}:aud" = "sts.amazonaws.com"
          "${local.github_issuer}:sub" = "repo:harshitgpt01@${var.publisher.owner_id}/cloudpixels@${var.publisher.repo_id}:environment:cloudpixels-publish"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "publisher" {
  count = local.publisher_count
  name  = "publish-worker"
  role  = aws_iam_role.publisher[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect    = "Allow"
        Action    = ["s3:PutObject"]
        Resource  = "arn:aws:s3:::${var.name}-state/approvals/consumed/*"
        Condition = { StringEquals = { "s3:if-none-match" = "*" } }
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage",
          "ecr:InitiateLayerUpload", "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload", "ecr:PutImage"
        ]
        Resource = aws_ecr_repository.worker.arn
      }
    ]
  })
}
