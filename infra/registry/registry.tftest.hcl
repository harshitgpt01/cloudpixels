mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iam_openid_connect_provider" {
    defaults = {
      arn            = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
      client_id_list = ["sts.amazonaws.com"]
    }
  }
}
variables {
  name = "cloudpixels-demo"
}
run "immutable_registry" {
  command = plan
  assert {
    condition     = length(aws_iam_role.publisher) == 0 && length(aws_iam_role_policy.publisher) == 0 && length(data.aws_iam_openid_connect_provider.github) == 0
    error_message = "The default registry must work without an identity provider or publisher."
  }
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

run "scoped_frontend_publisher" {
  command = plan
  variables {
    publisher                 = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
    enable_frontend_publisher = true
  }
  assert {
    condition     = one(jsondecode(aws_iam_role.frontend_publisher[0].assume_role_policy).Statement).Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:harshitgpt01@123/cloudpixels@456:environment:cloudpixels-frontend"
    error_message = "Trust only the frontend environment for the selected repository."
  }
  assert {
    condition     = alltrue([for statement in jsondecode(aws_iam_role_policy.frontend_publisher[0].policy).Statement : startswith(statement.Resource, "arn:aws:s3:::cloudpixels-demo-ui")])
    error_message = "Frontend role must access only the UI bucket."
  }
}

run "scoped_api_deployer" {
  command = plan
  variables {
    publisher           = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
    enable_api_deployer = true
  }
  assert {
    condition     = one(jsondecode(aws_iam_role.api_deployer[0].assume_role_policy).Statement).Condition.StringEquals["token.actions.githubusercontent.com:sub"] == "repo:harshitgpt01@123/cloudpixels@456:environment:cloudpixels-api"
    error_message = "Trust only the API environment for the selected repository."
  }
  assert {
    condition     = length([for statement in jsondecode(aws_iam_role_policy.api_deployer[0].policy).Statement : statement if contains(statement.Action, "lambda:UpdateFunctionCode") && statement.Resource == "arn:aws:lambda:ap-south-1:123456789012:function:cloudpixels-demo-api"]) == 1
    error_message = "Limit code writes to the intended API Lambda."
  }
}

run "scoped_publisher" {
  command = apply
  variables {
    publisher = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
  }
  assert {
    condition = one(jsondecode(aws_iam_role.publisher[0].assume_role_policy).Statement) == {
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "repo:harshitgpt01@123/cloudpixels@456:environment:cloudpixels-publish"
        }
      }
    }
    error_message = "Trust only the approved issuer, audience, immutable repository and environment."
  }
  assert {
    condition = jsondecode(aws_iam_role_policy.publisher[0].policy).Statement == [
      { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
      { Effect = "Allow", Action = ["s3:PutObject"], Resource = "arn:aws:s3:::${var.name}-state/approvals/consumed/*", Condition = { StringEquals = { "s3:if-none-match" = "*" } } },
      {
        Effect   = "Allow"
        Resource = aws_ecr_repository.worker.arn
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage",
          "ecr:InitiateLayerUpload", "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload", "ecr:PutImage"
        ]
      }
    ]
    error_message = "Grant only login and worker repository upload operations."
  }
}

run "reject_foreign_account" {
  command = plan
  variables {
    publisher = { account_id = "999999999999", owner_id = "123", repo_id = "456" }
  }
  expect_failures = [aws_iam_role.publisher]
}

run "reject_wildcard" {
  command = plan
  variables {
    publisher = { account_id = "123456789012", owner_id = "123", repo_id = "*" }
  }
  expect_failures = [var.publisher]
}

run "reject_wrong_audience" {
  command = plan
  variables {
    publisher = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
  }
  override_data {
    target = data.aws_iam_openid_connect_provider.github
    values = { client_id_list = ["example.invalid"] }
  }
  expect_failures = [aws_iam_role.publisher]
}

run "deployer_needs_identity" {
  command = plan
  variables {
    enable_deployer = true
  }
  expect_failures = [var.enable_deployer]
}

run "reject_foreign_issuer" {
  command = plan
  variables {
    publisher       = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
    enable_deployer = true
  }
  override_data {
    target = data.aws_iam_openid_connect_provider.github
    values = { arn = "arn:aws:iam::999999999999:oidc-provider/token.actions.githubusercontent.com" }
  }
  expect_failures = [aws_iam_role.publisher]
}

run "separate_release_role" {
  command = apply
  variables {
    publisher       = { account_id = "123456789012", owner_id = "123", repo_id = "456" }
    enable_deployer = true
  }
  assert {
    condition = one(jsondecode(aws_iam_role.deployer[0].assume_role_policy).Statement) == {
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "repo:harshitgpt01@123/cloudpixels@456:environment:cloudpixels-deploy"
        }
      }
    }
    error_message = "Publishing must not grant deployment."
  }
  assert {
    condition = (
      one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s.Condition.ArnEquals["ecs:cluster"] if contains(s.Action, "ecs:ListTasks")]) == "arn:aws:ecs:ap-south-1:123456789012:cluster/cloudpixels-demo-worker" &&
      one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s.Resource if contains(s.Action, "ecs:DescribeTasks")]) == "arn:aws:ecs:ap-south-1:123456789012:task/cloudpixels-demo-worker/*"
    )
    error_message = "Scope task inspection to the worker cluster."
  }
  assert {
    condition = (
      one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s.Resource if contains(s.Action, "s3:DeleteObject")]) == "arn:aws:s3:::cloudpixels-demo-state/pipeline/terraform.tfstate.tflock" &&
      one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s.Resource if contains(s.Action, "s3:GetObjectVersion")]) == "arn:aws:s3:::cloudpixels-demo-state/reviewed/*" &&
      one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s.Resource if contains(s.Action, "ecs:UpdateService")]) == "arn:aws:ecs:ap-south-1:123456789012:service/cloudpixels-demo-worker/cloudpixels-demo-worker"
    )
    error_message = "Restrict state lock deletion, reviewed plan reads and service updates."
  }
  assert {
    condition = one([for s in jsondecode(aws_iam_role_policy.deployer[0].policy).Statement : s if contains(s.Action, "iam:PassRole")]) == {
      Effect    = "Allow"
      Action    = ["iam:PassRole"]
      Resource  = ["arn:aws:iam::123456789012:role/cloudpixels-demo-runtime", "arn:aws:iam::123456789012:role/cloudpixels-demo-execution"]
      Condition = { StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" } }
    }
    error_message = "Only pass the exact runtime and execution roles to ECS tasks."
  }
}
