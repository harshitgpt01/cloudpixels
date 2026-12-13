mock_provider "aws" {
  mock_data "aws_caller_identity" { defaults = { account_id = "123456789012" } }
  mock_data "aws_region" { defaults = { region = "ap-south-1" } }
}
variables {
  name             = "cloudpixels-demo"
  approved_account = "123456789012"
  lambda_zip       = "../../.local/app/lambda.zip"
  ui_lambda_zip    = "../../.local/app/ui-lambda.zip"
}
run "public_signup_app" {
  command = plan
  override_resource {
    target          = aws_apigatewayv2_api.api
    values          = { api_endpoint = "https://abcdef1234.execute-api.ap-south-1.amazonaws.com", execution_arn = "arn:aws:execute-api:ap-south-1:123456789012:abcdef1234" }
    override_during = plan
  }
  assert {
    condition     = !one(aws_cognito_user_pool.users.admin_create_user_config).allow_admin_create_user_only && contains(aws_cognito_user_pool.users.username_attributes, "email") && contains(aws_cognito_user_pool.users.auto_verified_attributes, "email") && !aws_cognito_user_pool_client.ui.generate_secret && contains(aws_cognito_user_pool_client.ui.allowed_oauth_flows, "code") && !contains(aws_cognito_user_pool_client.ui.allowed_oauth_flows, "implicit")
    error_message = "Identity must allow signup with email verification and authorization code without a client secret."
  }
  assert {
    condition     = length(aws_apigatewayv2_route.jobs) == 4 && alltrue([for route in aws_apigatewayv2_route.jobs : route.authorization_type == "JWT"]) && length(aws_apigatewayv2_route.frontend) == 3 && alltrue([for route in aws_apigatewayv2_route.frontend : route.authorization_type == "NONE"]) && toset(aws_cognito_user_pool_client.ui.callback_urls) == toset(["https://abcdef1234.execute-api.ap-south-1.amazonaws.com/callback"])
    error_message = "Job routes require JWT and the frontend callback must use the API origin."
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.ui.block_public_policy && aws_s3_bucket_public_access_block.ui.restrict_public_buckets && aws_cloudfront_origin_access_control.ui.signing_behavior == "always" && !aws_s3_bucket.ui.force_destroy
    error_message = "The site bucket must remain private and protected from forced deletion."
  }
  assert {
    condition     = local.input_bucket == "cloudpixels-demo-inputs" && local.output_bucket == "cloudpixels-demo-outputs" && local.jobs_table == "cloudpixels-demo-jobs" && aws_lambda_function.api.runtime == "python3.12"
    error_message = "The API must use the existing pipeline and the packaged runtime."
  }
}
