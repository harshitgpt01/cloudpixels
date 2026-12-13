variable "enable_scaling" {
  type        = bool
  description = "Enable only for a separately approved release and scaling test."
  default     = false
  validation {
    condition     = !var.enable_scaling || var.release != null
    error_message = "Scaling requires a worker release."
  }
}

locals {
  scaling_count = var.enable_scaling && var.release != null ? 1 : 0
  # Bounds are relative to the alarm threshold, not the raw message count.
  wake_threshold = 1
  backlog        = [1, 6, 16, 31]
  queue_metrics = {
    visible  = "ApproximateNumberOfMessagesVisible"
    inflight = "ApproximateNumberOfMessagesNotVisible"
  }
}

resource "aws_appautoscaling_target" "worker" {
  count              = local.scaling_count
  min_capacity       = 0
  max_capacity       = 4
  resource_id        = "service/${aws_ecs_cluster.worker.name}/${aws_ecs_service.worker[0].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "backlog" {
  count              = local.scaling_count
  name               = "${var.name}-backlog"
  policy_type        = "StepScaling"
  resource_id        = aws_appautoscaling_target.worker[0].resource_id
  scalable_dimension = aws_appautoscaling_target.worker[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.worker[0].service_namespace

  step_scaling_policy_configuration {
    adjustment_type         = "ExactCapacity"
    cooldown                = 60
    metric_aggregation_type = "Maximum"
    dynamic "step_adjustment" {
      for_each = local.backlog
      content {
        metric_interval_lower_bound = step_adjustment.value - local.wake_threshold
        metric_interval_upper_bound = try(local.backlog[step_adjustment.key + 1] - local.wake_threshold, null)
        scaling_adjustment          = step_adjustment.key + 1
      }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "backlog" {
  count               = local.scaling_count
  alarm_name          = "${var.name}-backlog"
  namespace           = "AWS/SQS"
  metric_name         = local.queue_metrics.visible
  dimensions          = { QueueName = aws_sqs_queue.work.name }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = local.wake_threshold
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_appautoscaling_policy.backlog[0].arn]
}

# Inspect the alarm state during the demo. No notification recipient is approved.
resource "aws_cloudwatch_metric_alarm" "dead_letters" {
  count               = local.scaling_count
  alarm_name          = "${var.name}-dead-letters"
  namespace           = "AWS/SQS"
  metric_name         = local.queue_metrics.visible
  dimensions          = { QueueName = aws_sqs_queue.dead.name }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "missing"
}

resource "aws_appautoscaling_policy" "idle" {
  count              = local.scaling_count
  name               = "${var.name}-idle"
  policy_type        = "StepScaling"
  resource_id        = aws_appautoscaling_target.worker[0].resource_id
  scalable_dimension = aws_appautoscaling_target.worker[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.worker[0].service_namespace

  step_scaling_policy_configuration {
    adjustment_type         = "ExactCapacity"
    cooldown                = 180
    metric_aggregation_type = "Maximum"
    step_adjustment {
      metric_interval_upper_bound = 0
      scaling_adjustment          = 0
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "idle" {
  count               = local.scaling_count
  alarm_name          = "${var.name}-idle"
  comparison_operator = "LessThanOrEqualToThreshold"
  threshold           = 0
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_appautoscaling_policy.idle[0].arn]

  metric_query {
    id = "busy"
    # Missing visible data blocks idle; missing in-flight data is treated as zero.
    expression  = "FILL(visible, 1) + FILL(inflight, 0)"
    return_data = true
  }
  dynamic "metric_query" {
    for_each = local.queue_metrics
    content {
      id          = metric_query.key
      return_data = false
      metric {
        metric_name = metric_query.value
        namespace   = "AWS/SQS"
        dimensions  = { QueueName = aws_sqs_queue.work.name }
        period      = 60
        stat        = "Maximum"
      }
    }
  }
}
