terraform {
  required_version = "~> 1.15.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  backend "s3" {
    key          = "app/terraform.tfstate"
    region       = "ap-south-1"
    encrypt      = true
    use_lockfile = true
  }
}

variable "approved_account" { type = string }
variable "name" {
  type = string
  validation {
    condition     = can(regex("^cloudpixels-[a-z0-9]{3,32}$", var.name))
    error_message = "Use the existing approved CloudPixels prefix."
  }
}
variable "lambda_zip" { type = string }
variable "ui_lambda_zip" { type = string }
provider "aws" {
  region              = "ap-south-1"
  allowed_account_ids = [var.approved_account]
}
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
locals {
  input_bucket  = "${var.name}-inputs"
  output_bucket = "${var.name}-outputs"
  jobs_table    = "${var.name}-jobs"
  origin        = aws_apigatewayv2_api.api.api_endpoint
}
