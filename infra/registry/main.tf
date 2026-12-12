terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "name" {
  type = string
  validation {
    condition     = can(regex("^cloudpixels-[a-z0-9]{3,32}$", var.name))
    error_message = "Use the same CloudPixels environment prefix as the pipeline."
  }
}

data "aws_region" "current" {}

resource "aws_ecr_repository" "worker" {
  name                 = "${var.name}-worker"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false
  encryption_configuration {
    encryption_type = "AES256"
  }
  lifecycle {
    precondition {
      condition     = data.aws_region.current.region == "ap-south-1"
      error_message = "Only Mumbai is in scope."
    }
  }
}

output "repository_url" {
  value = aws_ecr_repository.worker.repository_url
}
