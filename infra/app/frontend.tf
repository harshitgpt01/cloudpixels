resource "aws_cloudwatch_log_group" "frontend" {
  name              = "/aws/lambda/${var.name}-frontend"
  retention_in_days = 7
}
resource "aws_iam_role" "frontend" {
  name               = "${var.name}-frontend"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role_policy" "frontend" {
  name = "read-ui"
  role = aws_iam_role.frontend.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = "${aws_s3_bucket.ui.arn}/*" },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.frontend.arn}:*" }
  ] })
}
resource "aws_lambda_function" "frontend" {
  function_name    = "${var.name}-frontend"
  role             = aws_iam_role.frontend.arn
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  handler          = "ui_server.handler.handler"
  filename         = var.ui_lambda_zip
  source_code_hash = filebase64sha256(var.ui_lambda_zip)
  timeout          = 10
  environment { variables = { UI_BUCKET = aws_s3_bucket.ui.bucket } }
  depends_on = [aws_cloudwatch_log_group.frontend, aws_iam_role_policy.frontend]
}
resource "aws_apigatewayv2_integration" "frontend" {
  api_id                 = aws_apigatewayv2_api.api.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.frontend.invoke_arn
  payload_format_version = "2.0"
}
resource "aws_apigatewayv2_route" "frontend" {
  for_each           = toset(["GET /", "GET /callback", "GET /assets/{proxy+}"])
  api_id             = aws_apigatewayv2_api.api.id
  route_key          = each.value
  target             = "integrations/${aws_apigatewayv2_integration.frontend.id}"
  authorization_type = "NONE"
}
resource "aws_lambda_permission" "frontend" {
  statement_id  = "AllowFrontendHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.frontend.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.api.execution_arn}/*/GET/*"
}
