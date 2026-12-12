terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "approved_account" {
  description = "Private account allowlist for the initial operator identity. No default."
  type        = string
  sensitive   = true
  nullable    = false
  validation {
    condition     = can(regex("^[0-9]{12}$", var.approved_account))
    error_message = "Supply the approved twelve-digit AWS account."
  }
}

provider "aws" {
  region              = "ap-south-1"
  allowed_account_ids = [var.approved_account]
}

resource "aws_iam_user" "operator" {
  name          = "cloudpixels-operator"
  force_destroy = false
  lifecycle {
    prevent_destroy = true
  }
}

# Console password and MFA enrollment are deliberately outside Terraform state.
resource "aws_iam_user_policy_attachment" "signin" {
  user       = aws_iam_user.operator.name
  policy_arn = "arn:aws:iam::aws:policy/SignInLocalDevelopmentAccess"
}
