output "site_url" { value = local.origin }
output "api_url" { value = aws_apigatewayv2_api.api.api_endpoint }
output "cognito_authority" { value = "https://cognito-idp.ap-south-1.amazonaws.com/${aws_cognito_user_pool.users.id}" }
output "cognito_domain" { value = "https://${aws_cognito_user_pool_domain.ui.domain}.auth.ap-south-1.amazoncognito.com" }
output "cognito_client_id" { value = aws_cognito_user_pool_client.ui.id }
output "ui_bucket" { value = aws_s3_bucket.ui.id }
