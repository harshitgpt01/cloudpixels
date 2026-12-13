variable "enable_deployer" {
  type    = bool
  default = false
  validation {
    condition     = !var.enable_deployer || var.publisher != null
    error_message = "Verify the GitHub identity and publisher configuration first."
  }
}

locals {
  deploy_count = var.enable_deployer && var.publisher != null ? 1 : 0
  ecs_prefix   = var.publisher == null ? "" : "arn:aws:ecs:ap-south-1:${var.publisher.account_id}"
  worker       = "${var.name}-worker"
  state_bucket = "arn:aws:s3:::${var.name}-state"
  state_path   = "${local.state_bucket}/pipeline/terraform.tfstate"
}

resource "aws_iam_role" "deployer" {
  count      = local.deploy_count
  name       = "${var.name}-deployer"
  depends_on = [aws_iam_role.publisher]
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = data.aws_iam_openid_connect_provider.github[0].arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = { StringEquals = {
        "${local.github_issuer}:aud" = "sts.amazonaws.com"
        "${local.github_issuer}:sub" = "repo:harshitgpt01@${var.publisher.owner_id}/cloudpixels@${var.publisher.repo_id}:environment:cloudpixels-deploy"
      } }
    }]
  })
}

resource "aws_iam_role_policy" "deployer" {
  count = local.deploy_count
  name  = "roll-worker"
  role  = aws_iam_role.deployer[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:PutObject"], Resource = "${local.state_bucket}/approvals/consumed/*",
      Condition = { StringEquals = { "s3:if-none-match" = "*" } } },
      { Effect = "Allow", Action = ["ecr:BatchGetImage"], Resource = aws_ecr_repository.worker.arn },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = local.state_bucket,
      Condition = { StringLike = { "s3:prefix" = ["pipeline/*", "env:/*"] } } },
      { Effect = "Allow", Action = ["s3:GetObjectVersion"], Resource = "${local.state_bucket}/reviewed/*" },
      { Effect = "Allow", Action = ["s3:GetObject"], Resource = "${local.state_bucket}/known-good/${local.worker}/*" },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject"], Resource = local.state_path },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${local.state_path}.tflock" },
      { Effect = "Allow", Action = ["ecs:DescribeServices", "ecs:UpdateService", "ecs:ListTagsForResource"],
      Resource = "${local.ecs_prefix}:service/${local.worker}/${local.worker}" },
      { Effect = "Allow", Action = ["ecs:ListTasks"], Resource = "*",
      Condition = { ArnEquals = { "ecs:cluster" = "${local.ecs_prefix}:cluster/${local.worker}" } } },
      { Effect = "Allow", Action = ["ecs:DescribeTasks"],
      Resource = "${local.ecs_prefix}:task/${local.worker}/*" },
      { Effect = "Allow", Action = ["ecs:DeregisterTaskDefinition", "ecs:ListTagsForResource"],
      Resource = "${local.ecs_prefix}:task-definition/${local.worker}:*" },
      { Effect = "Allow", Action = ["ecs:RegisterTaskDefinition", "ecs:DescribeTaskDefinition"], Resource = "*",
      Condition = { StringEquals = { "aws:RequestedRegion" = "ap-south-1" } } },
      { Effect   = "Allow", Action = ["iam:PassRole"],
        Resource = [for role in ["runtime", "execution"] : "arn:aws:iam::${var.publisher.account_id}:role/${var.name}-${role}"],
      Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } } }
    ]
  })
}
