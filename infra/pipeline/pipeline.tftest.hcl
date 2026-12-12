mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b"] }
  }
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

override_resource {
  target = aws_iam_role.task["runtime"]
  values = { arn = "arn:aws:iam::123456789012:role/cloudpixels-demo-runtime" }
}
override_resource {
  target = aws_iam_role.task["execution"]
  values = { arn = "arn:aws:iam::123456789012:role/cloudpixels-demo-execution" }
}
override_resource {
  target = aws_ecs_task_definition.worker
  values = { arn = "arn:aws:ecs:ap-south-1:123456789012:task-definition/cloudpixels-demo-worker:1" }
}
override_resource {
  target = aws_ecs_cluster.worker
  values = { id = "arn:aws:ecs:ap-south-1:123456789012:cluster/cloudpixels-demo-worker" }
}

variables {
  name = "cloudpixels-demo"
}

run "pipeline" {
  command = apply
  assert {
    condition = (
      length(aws_ecs_service.worker) == 0 && length(aws_ecs_task_definition.worker) == 0 &&
      length(data.aws_ecr_image.worker) == 0 && length(aws_cloudwatch_log_group.worker) == 0 &&
      length(distinct(aws_subnet.public[*].availability_zone)) == 2 &&
      length(aws_security_group.worker.ingress) == 0 &&
      one(aws_security_group.worker.egress).from_port == 443 &&
      one(aws_security_group.worker.egress).to_port == 443 &&
      one(aws_security_group.worker.egress).protocol == "tcp"
    )
    error_message = "Foundation must be idle and limited to outbound HTTPS across two zones."
  }
  assert {
    condition = (
      length(aws_iam_role.task) == 2 &&
      jsondecode(aws_iam_role.task["runtime"].assume_role_policy).Statement[0].Condition.StringEquals["aws:SourceAccount"] == "123456789012" &&
      [for s in jsondecode(aws_iam_role_policy.runtime.policy).Statement : s.Resource] == [
        aws_sqs_queue.work.arn, "${aws_s3_bucket.images["inputs"].arn}/*",
        "${aws_s3_bucket.images["outputs"].arn}/*", aws_dynamodb_table.jobs.arn
      ]
    )
    error_message = "Worker permissions must stay within pipeline resources."
  }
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

run "reject_tag" {
  command = plan
  variables {
    release = { digest = "latest", log_days = 7 }
  }
  expect_failures = [var.release]
}

run "digest_release" {
  command = apply
  variables {
    release = { digest = "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", log_days = 7 }
  }
  override_data {
    target = data.aws_ecr_repository.worker
    values = { repository_url = "example.invalid/cloudpixels-demo-worker" }
  }
  assert {
    condition = (
      aws_ecs_service.worker[0].desired_count == 0 &&
      aws_ecs_service.worker[0].launch_type == "FARGATE" &&
      one(aws_ecs_service.worker[0].network_configuration).assign_public_ip &&
      aws_ecs_task_definition.worker[0].task_role_arn == aws_iam_role.task["runtime"].arn &&
      aws_ecs_task_definition.worker[0].execution_role_arn == aws_iam_role.task["execution"].arn &&
      jsondecode(aws_ecs_task_definition.worker[0].container_definitions)[0].image == "example.invalid/cloudpixels-demo-worker@${var.release.digest}" &&
      aws_cloudwatch_log_group.worker[0].retention_in_days == var.release.log_days
    )
    error_message = "Release must use the selected digest and start idle with distinct roles."
  }
}
