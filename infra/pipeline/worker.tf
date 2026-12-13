variable "release" {
  description = "Leave null until the worker digest and log retention are approved."
  type = object({
    digest   = string
    log_days = number
  })
  default = null
  validation {
    condition = var.release == null ? true : (
      can(regex("^sha256:[0-9a-f]{64}$", var.release.digest)) &&
      contains([1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653], var.release.log_days)
    )
    error_message = "Use a lowercase sha256 digest and a finite CloudWatch retention period."
  }
}

locals {
  enabled     = var.release == null ? 0 : 1
  worker_name = "${var.name}-worker"
}

resource "aws_ecs_cluster" "worker" {
  name = local.worker_name
}

data "aws_ecr_repository" "worker" {
  count = local.enabled
  name  = local.worker_name
}

data "aws_ecr_image" "worker" {
  count           = local.enabled
  repository_name = data.aws_ecr_repository.worker[0].name
  image_digest    = var.release.digest
}

resource "aws_cloudwatch_log_group" "worker" {
  count             = local.enabled
  name              = "/ecs/${local.worker_name}"
  retention_in_days = var.release.log_days
}

resource "aws_ecs_task_definition" "worker" {
  lifecycle {
    create_before_destroy = true
  }
  count                    = local.enabled
  family                   = local.worker_name
  enable_fault_injection   = false
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  task_role_arn            = aws_iam_role.task["runtime"].arn
  execution_role_arn       = aws_iam_role.task["execution"].arn
  container_definitions = jsonencode([{
    name                   = "worker"
    essential              = true
    image                  = "${data.aws_ecr_repository.worker[0].repository_url}@${data.aws_ecr_image.worker[0].image_digest}"
    user                   = "10001:10001"
    readonlyRootFilesystem = true
    linuxParameters        = { capabilities = { add = [], drop = ["ALL"] } }
    mountPoints            = []
    portMappings           = []
    systemControls         = []
    volumesFrom            = []
    environment = [
      { name = "QUEUE_URL", value = aws_sqs_queue.work.url },
      { name = "INPUT_BUCKET", value = aws_s3_bucket.images["inputs"].bucket },
      { name = "OUTPUT_BUCKET", value = aws_s3_bucket.images["outputs"].bucket },
      { name = "JOBS_TABLE", value = aws_dynamodb_table.jobs.name }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.worker[0].name
        awslogs-region        = "ap-south-1"
        awslogs-stream-prefix = "worker"
      }
    }
  }])
}

resource "aws_ecs_service" "worker" {
  count                  = local.enabled
  name                   = local.worker_name
  cluster                = aws_ecs_cluster.worker.id
  task_definition        = aws_ecs_task_definition.worker[0].arn
  launch_type            = "FARGATE"
  desired_count          = 0
  enable_execute_command = false
  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = true
  }
  lifecycle {
    ignore_changes = [desired_count]
  }
  depends_on = [aws_iam_role_policy.runtime, aws_iam_role_policy.execution, aws_route_table_association.public]
}
