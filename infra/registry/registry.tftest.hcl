mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
}
variables {
  name = "cloudpixels-demo"
}
run "immutable_registry" {
  command = plan
  assert {
    condition     = aws_ecr_repository.worker.image_tag_mutability == "IMMUTABLE" && !aws_ecr_repository.worker.force_delete && aws_ecr_repository.worker.name == "cloudpixels-demo-worker"
    error_message = "Require immutable tags and protect populated repositories."
  }
}
run "reject_other_region" {
  command = plan
  override_data {
    target = data.aws_region.current
    values = { region = "us-east-1" }
  }
  expect_failures = [aws_ecr_repository.worker]
}
