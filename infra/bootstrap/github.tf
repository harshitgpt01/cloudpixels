# Optional account-wide identity provider. Never import, replace or delete a shared issuer.
variable "github_provider_account" {
  type    = string
  default = null
  validation {
    condition     = var.github_provider_account == null || can(regex("^[0-9]{12}$", var.github_provider_account))
    error_message = "The new issuer requires a reviewed AWS account."
  }
}

data "aws_caller_identity" "github" {
  count = var.github_provider_account == null ? 0 : 1
}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.github_provider_account == null ? 0 : 1
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  lifecycle {
    prevent_destroy = true
    precondition {
      condition     = data.aws_caller_identity.github[0].account_id == var.github_provider_account
      error_message = "The identity provider account has changed."
    }
  }
}
