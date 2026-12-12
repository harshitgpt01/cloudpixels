mock_provider "aws" {}

run "sign_in_only" {
  command = plan
  variables { approved_account = "123456789012" }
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
