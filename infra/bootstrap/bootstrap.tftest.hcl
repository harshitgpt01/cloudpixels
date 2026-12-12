mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
}
variables {
  name = "cloudpixels-demo"
}
run "private_state" {
  command = apply
  assert {
    condition = (
      output.state_bucket == "cloudpixels-demo-state" &&
      !aws_s3_bucket.state.force_destroy &&
      one(aws_s3_bucket_versioning.state.versioning_configuration).status == "Enabled" &&
      aws_s3_bucket_public_access_block.state.block_public_policy &&
      aws_s3_bucket_public_access_block.state.block_public_acls &&
      aws_s3_bucket_public_access_block.state.ignore_public_acls &&
      aws_s3_bucket_public_access_block.state.restrict_public_buckets &&
      one(one(aws_s3_bucket_server_side_encryption_configuration.state.rule).apply_server_side_encryption_by_default).sse_algorithm == "AES256" &&
      jsondecode(aws_s3_bucket_policy.state.policy).Statement[0].Effect == "Deny" &&
      jsondecode(aws_s3_bucket_policy.state.policy).Statement[0].Condition.Bool["aws:SecureTransport"] == "false"
    )
    error_message = "State must be private, versioned, encrypted and TLS-only."
  }
}
run "wrong_region" {
  command = plan
  override_data {
    target = data.aws_region.current
    values = { region = "eu-west-1" }
  }
  expect_failures = [aws_s3_bucket.state]
}
