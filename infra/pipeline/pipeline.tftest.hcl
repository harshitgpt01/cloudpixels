mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

variables {
  name = "cloudpixels-demo"
}

run "pipeline" {
  command = apply
  assert {
    condition = (
      aws_s3_bucket_notification.uploads.bucket == aws_s3_bucket.images["inputs"].id &&
      one(aws_s3_bucket_notification.uploads.queue).queue_arn == aws_sqs_queue.work.arn &&
      contains(one(aws_s3_bucket_notification.uploads.queue).events, "s3:ObjectCreated:*") &&
      !aws_sqs_queue.work.fifo_queue &&
      jsondecode(aws_sqs_queue.work.redrive_policy).maxReceiveCount == 3 &&
      jsondecode(aws_sqs_queue.work.redrive_policy).deadLetterTargetArn == aws_sqs_queue.dead.arn &&
      aws_sqs_queue.dead.message_retention_seconds == 604800
    )
    error_message = "Upload routing or redrive changed."
  }
  assert {
    condition = (
      jsondecode(aws_sqs_queue_policy.uploads.policy).Statement[0].Condition.ArnEquals["aws:SourceArn"] == aws_s3_bucket.images["inputs"].arn &&
      jsondecode(aws_sqs_queue_policy.uploads.policy).Statement[0].Condition.StringEquals["aws:SourceAccount"] == "123456789012" &&
      alltrue([for b in aws_s3_bucket_public_access_block.images : b.block_public_acls && b.ignore_public_acls && b.block_public_policy && b.restrict_public_buckets])
    )
    error_message = "Bucket isolation or S3 sender restrictions missing."
  }
  assert {
    condition = (
      one(one(aws_s3_bucket_lifecycle_configuration.images["inputs"].rule).expiration).days == 1 &&
      one(one(aws_s3_bucket_lifecycle_configuration.images["outputs"].rule).expiration).days == 7 &&
      one(aws_dynamodb_table.jobs.ttl).enabled &&
      one(aws_dynamodb_table.jobs.ttl).attribute_name == "expires_at"
    )
    error_message = "Cleanup configuration changed."
  }
}

run "reject_wrong_region" {
  command = plan
  override_data {
    target = data.aws_region.current
    values = { region = "us-east-1" }
  }
  expect_failures = [aws_s3_bucket.images]
}
