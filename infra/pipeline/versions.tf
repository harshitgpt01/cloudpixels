terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

variable "name" {
  type        = string
  description = "Unique lowercase CloudPixels environment prefix for both buckets."
  validation {
    condition     = can(regex("^cloudpixels-[a-z0-9]{3,32}$", var.name))
    error_message = "Use cloudpixels- and 3 to 32 lowercase letters or digits."
  }
}
