data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

data "aws_region" "current" {}

locals {
  account   = data.aws_caller_identity.current.account_id
  partition = data.aws_partition.current.partition
  region    = data.aws_region.current.region
  # the OIDC subject prefix in the immutable-id form: repo:<owner>@<owner id>/<repo>@<repo id>
  github_subject = "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repo}@${var.github_repo_id}"
  state_bucket   = "${var.project}-tfstate-${local.account}"
  # the repos the deploy identities trust: the app repos (deploy_repos), or this one
  deploy_subjects = length(var.deploy_repos) > 0 ? [for r in var.deploy_repos : "repo:${var.github_owner}@${var.github_owner_id}/${r.repo}@${r.repo_id}"] : [local.github_subject]
  # Pull requests run branch code, and a plan can run code (external data sources, providers), so a pull request
  # may plan only the environments below; production is planned on main, in a job behind its environment's rules.
  pr_plannable = [for env in var.environments : env if env != "production"]
  # every environment but this one: its roles are denied anything tagged with these
  others = { for env in var.environments : env => [for other in var.environments : other if other != env] }
}

# The state bucket: versioned (every state can be restored), encrypted, never public, TLS only.
module "state_bucket" {
  source  = "terraform-aws-modules/s3-bucket/aws"
  version = "5.18.0"

  bucket = local.state_bucket

  versioning = {
    enabled = true
  }
  server_side_encryption_configuration = {
    rule = {
      apply_server_side_encryption_by_default = {
        sse_algorithm = "aws:kms"
      }
      bucket_key_enabled = true
    }
  }

  block_public_acls                     = true
  block_public_policy                   = true
  ignore_public_acls                    = true
  restrict_public_buckets               = true
  attach_deny_insecure_transport_policy = true
  control_object_ownership              = true
  object_ownership                      = "BucketOwnerEnforced"
}

# One image repository per app, <project>-<app>, shared by every environment: the deploy workflow builds an image
# once and promotes the same one from staging to production. Tags are immutable (each image is its git SHA, so a
# rollback is exact), images are scanned on push, and the last var.image_count are kept.
module "ecr" {
  source   = "terraform-aws-modules/ecr/aws"
  version  = "3.2.1"
  for_each = toset(var.apps)

  repository_name                 = "${var.project}-${each.key}"
  repository_image_tag_mutability = "IMMUTABLE"
  repository_image_scan_on_push   = true
  create_repository_policy        = false
  repository_lifecycle_policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last ${var.image_count} images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = var.image_count }
      action       = { type = "expire" }
    }]
  })
}

# GitHub Actions signs in with OIDC: no long-lived AWS keys in the repo.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# Trust for each role: GitHub's OIDC provider, this repo (by its immutable ids), and one subject.
data "aws_iam_policy_document" "trust" {
  for_each = merge([
    for env in var.environments : {
      "plan-${env}"  = ["${local.github_subject}:${contains(local.pr_plannable, env) ? "pull_request" : "environment:${env}"}"]
      "apply-${env}" = ["${local.github_subject}:environment:${env}"]
      # <env>-migrations, where the deploy workflow's migration job waits for an approval (N6): only when listed
      "deploy-${env}" = flatten([for repo in local.deploy_subjects : concat(["${repo}:environment:${env}"], contains(var.migration_approval_environments, env) ? ["${repo}:environment:${env}-migrations"] : [])])
    }
  ]...)

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = each.value
    }
  }
}

# ---- plan: one read-only role per environment ---------------------------------------------------------------
# Trusted for pull requests, except production's, which is trusted only for a job in the production environment.
# ReadOnlyAccess can read any S3 object and SSM parameter, so the Deny statements keep each role to its own state:
# no other environment's state, no secret values, and only AWS's public parameters (the AMI id).
data "aws_iam_policy_document" "plan_state" {
  for_each = toset(var.environments)

  statement {
    actions   = ["s3:ListBucket"]
    resources = [module.state_bucket.s3_bucket_arn]
  }
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${module.state_bucket.s3_bucket_arn}/${each.key}/*"]
  }
  statement {
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${module.state_bucket.s3_bucket_arn}/${each.key}/*.tflock"]
  }
  statement {
    sid           = "NoOtherObjects"
    effect        = "Deny"
    actions       = ["s3:GetObject", "s3:GetObjectVersion"]
    not_resources = ["${module.state_bucket.s3_bucket_arn}/${each.key}/*"]
  }
  statement {
    sid       = "NoSecretValues"
    effect    = "Deny"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["*"]
  }
  statement {
    sid           = "OnlyPublicParameters"
    effect        = "Deny"
    actions       = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath", "ssm:GetParameterHistory"]
    not_resources = ["arn:${local.partition}:ssm:*::parameter/aws/service/*"]
  }
}

resource "aws_iam_role" "plan" {
  for_each = toset(var.environments)

  name               = "${var.project}-tf-plan-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.trust["plan-${each.key}"].json
}

resource "aws_iam_role_policy_attachment" "plan_read_only" {
  for_each = aws_iam_role.plan

  role       = each.value.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role_policy" "plan_state" {
  for_each = aws_iam_role.plan

  name   = "terraform-state-read"
  role   = each.value.id
  policy = data.aws_iam_policy_document.plan_state[each.key].json
}

# ---- apply: one role per environment ------------------------------------------------------------------------
# Trusted only for a job in that GitHub environment, so the environment's protection rules (required reviewers on
# production) guard the credentials. Each role reaches only its own state, the services the root uses, and IAM under
# `<project>-<env>-`, inside a permissions boundary that also caps every role the root creates.
# TODO: widen per service as you add resources (local.services); never AdministratorAccess. Stronger still: one AWS
# account per environment (AWS Organizations), so a mistake in dev cannot reach production at all.
locals {
  iam_own = {
    for env in var.environments : env => [
      "arn:${local.partition}:iam::${local.account}:role/${var.project}-${env}-*",
      "arn:${local.partition}:iam::${local.account}:policy/${var.project}-${env}-*",
      "arn:${local.partition}:iam::${local.account}:instance-profile/${var.project}-${env}-*",
    ]
  }
  boundary_arn = { for env in var.environments : env => "arn:${local.partition}:iam::${local.account}:policy/${var.project}-tf-apply-boundary-${env}" }
  # What the root creates, and what the roles it creates use at run time (pulling images, logs, Session Manager).
  # These services have no name-scoped ARN for every action; another environment's resources are denied by tag.
  services = [
    "ec2:*", "elasticloadbalancing:*", "rds:*", "logs:*", "cloudwatch:*", "budgets:*", "kms:*", "acm:*",
    "route53:*", "ssm:*", "ssmmessages:*", "ec2messages:*", "sts:GetCallerIdentity",
    # the images: read only (bootstrap/ owns the repositories)
    "ecr:GetAuthorizationToken", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability",
    "ecr:Describe*", "ecr:List*",
    "ecs:*", "application-autoscaling:*",
  ]
  # Secrets carry the environment in their name (secrets.tf): only this environment's, plus the master password
  # secret RDS makes for the database (rds!db-<id>); another environment's database secret is denied below.
  own_secrets = {
    for env in var.environments : env => [
      "arn:${local.partition}:secretsmanager:*:${local.account}:secret:${var.project}/${env}/*",
      "arn:${local.partition}:secretsmanager:*:${local.account}:secret:rds!*",
    ]
  }
}

# The boundary on the apply role and on every role the root creates: at most the environment's services, its own
# secrets, state and IAM under its own prefix, whatever policy the role has. A role made without this boundary, or a
# change to it, is denied, so the apply role cannot make itself (or a role it can pass) a wider one. Anything tagged
# with another environment is denied (the root's default_tags set Environment), so a shared account still keeps dev
# away from production.
#trivy:ignore:AVD-AWS-0057 service-wide actions for the services this root uses, minus other environments (Deny below)
data "aws_iam_policy_document" "apply_boundary" {
  for_each = toset(var.environments)

  statement {
    sid       = "Services"
    actions   = local.services
    resources = ["*"]
  }
  statement {
    sid       = "OwnSecrets"
    actions   = ["secretsmanager:*"]
    resources = local.own_secrets[each.key]
  }
  statement {
    sid       = "SecretsList"
    actions   = ["secretsmanager:ListSecrets", "secretsmanager:GetRandomPassword"]
    resources = ["*"]
  }
  statement {
    sid       = "OwnState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${module.state_bucket.s3_bucket_arn}/${each.key}/*"]
  }
  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [module.state_bucket.s3_bucket_arn]
  }
  statement {
    sid       = "IamRead"
    actions   = ["iam:Get*", "iam:List*"]
    resources = ["*"]
  }
  statement {
    sid       = "IamOwnPrefix"
    actions   = ["iam:*"]
    resources = local.iam_own[each.key]
  }
  statement {
    sid       = "ServiceLinkedRoles"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["arn:${local.partition}:iam::${local.account}:role/aws-service-role/*"]
  }
  dynamic "statement" {
    for_each = length(local.others[each.key]) > 0 ? [1] : []
    content {
      sid       = "NotOtherEnvironments"
      effect    = "Deny"
      actions   = ["*"]
      resources = ["*"]
      condition {
        test     = "StringEquals"
        variable = "aws:ResourceTag/Environment"
        values   = local.others[each.key]
      }
    }
  }
  dynamic "statement" {
    for_each = length(local.others[each.key]) > 0 ? [1] : []
    content {
      sid       = "NoTaggingAsOtherEnvironments"
      effect    = "Deny"
      actions   = ["*"]
      resources = ["*"]
      condition {
        test     = "StringEquals"
        variable = "aws:RequestTag/Environment"
        values   = local.others[each.key]
      }
    }
  }
  dynamic "statement" {
    for_each = length(local.others[each.key]) > 0 ? [1] : []
    content {
      sid       = "NotOtherEnvironmentsDatabaseSecrets"
      effect    = "Deny"
      actions   = ["secretsmanager:*"]
      resources = ["*"]
      condition {
        test     = "StringLike"
        variable = "aws:ResourceTag/aws:rds:primaryDBInstanceArn"
        values   = [for other in local.others[each.key] : "arn:${local.partition}:rds:*:${local.account}:db:${var.project}-${other}"]
      }
    }
  }
  statement {
    sid       = "NoUsersOrKeys"
    effect    = "Deny"
    actions   = ["iam:CreateUser", "iam:AttachUserPolicy", "iam:PutUserPolicy", "iam:CreateAccessKey", "iam:CreateLoginProfile"]
    resources = ["*"]
  }
  statement {
    sid       = "BoundaryPolicyStays"
    effect    = "Deny"
    actions   = ["iam:CreatePolicyVersion", "iam:DeletePolicy", "iam:DeletePolicyVersion", "iam:SetDefaultPolicyVersion"]
    resources = [local.boundary_arn[each.key]]
  }
  statement {
    sid       = "NoBoundaryRemoval"
    effect    = "Deny"
    actions   = ["iam:DeleteRolePermissionsBoundary"]
    resources = ["*"]
  }
  statement {
    sid       = "NewRolesCarryTheBoundary"
    effect    = "Deny"
    actions   = ["iam:CreateRole", "iam:PutRolePermissionsBoundary", "iam:AttachRolePolicy", "iam:PutRolePolicy"]
    resources = ["*"]
    condition {
      test     = "StringNotEquals"
      variable = "iam:PermissionsBoundary"
      values   = [local.boundary_arn[each.key]]
    }
  }
  statement {
    sid    = "IamOnlyUnderOwnPrefix"
    effect = "Deny"
    actions = [
      "iam:Add*", "iam:Attach*", "iam:Create*", "iam:Delete*", "iam:Detach*", "iam:PassRole", "iam:Put*",
      "iam:Remove*", "iam:Set*", "iam:Tag*", "iam:Untag*", "iam:Update*",
    ]
    # includes iam:UpdateAssumeRolePolicy: no trust policy outside the prefix changes
    not_resources = concat(local.iam_own[each.key], [
      "arn:${local.partition}:iam::${local.account}:role/aws-service-role/*",
    ])
  }
}

resource "aws_iam_policy" "apply_boundary" {
  for_each = toset(var.environments)

  name   = "${var.project}-tf-apply-boundary-${each.key}"
  policy = data.aws_iam_policy_document.apply_boundary[each.key].json
}

# The apply role's own policy: the same services, its own secrets and state, and IAM under its own prefix.
#trivy:ignore:AVD-AWS-0057 scoped to the services the root uses; see the TODO above
data "aws_iam_policy_document" "apply" {
  for_each = toset(var.environments)

  statement {
    sid       = "OwnStateOnly"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${module.state_bucket.s3_bucket_arn}/${each.key}/*"]
  }
  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [module.state_bucket.s3_bucket_arn]
  }
  statement {
    sid       = "ServicesThisRootUses"
    actions   = local.services
    resources = ["*"]
  }
  statement {
    sid       = "OwnSecrets"
    actions   = ["secretsmanager:*"]
    resources = local.own_secrets[each.key]
  }
  statement {
    sid       = "SecretsList"
    actions   = ["secretsmanager:ListSecrets", "secretsmanager:GetRandomPassword"]
    resources = ["*"]
  }
  statement {
    sid       = "IamRead"
    actions   = ["iam:Get*", "iam:List*"]
    resources = ["*"]
  }
  statement {
    sid       = "IamOwnPrefix"
    actions   = ["iam:*"]
    resources = local.iam_own[each.key]
  }
  statement {
    sid       = "ServiceLinkedRoles"
    actions   = ["iam:CreateServiceLinkedRole"]
    resources = ["arn:${local.partition}:iam::${local.account}:role/aws-service-role/*"]
  }
}

resource "aws_iam_role" "apply" {
  for_each = toset(var.environments)

  name                 = "${var.project}-tf-apply-${each.key}"
  assume_role_policy   = data.aws_iam_policy_document.trust["apply-${each.key}"].json
  permissions_boundary = aws_iam_policy.apply_boundary[each.key].arn
}

resource "aws_iam_role_policy" "apply" {
  for_each = aws_iam_role.apply

  name   = "terraform-apply"
  role   = each.value.id
  policy = data.aws_iam_policy_document.apply[each.key].json
}

# ---- deploy: one role per environment, for the app repos' deploy workflows (AWS_ROLE_ARN) ---------------------
# Exactly what deploy.yml and rollback.yml call: push the apps' images,
# update this environment's ECS services and run the migration task in its cluster,
# snapshot this environment's database before a migration,
# and nothing else. Trusted for jobs in that GitHub environment of the repos in deploy_repos (the app repos).
#trivy:ignore:AVD-AWS-0057 ecr:GetAuthorizationToken and the describe calls have no resource-level permissions
data "aws_iam_policy_document" "deploy" {
  for_each = toset(var.environments)

  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken", "sts:GetCallerIdentity"]
    resources = ["*"]
  }
  statement {
    sid = "PushTheAppImages"
    actions = [
      "ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload", "ecr:UploadLayerPart", "ecr:CompleteLayerUpload",
      "ecr:PutImage", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:DescribeImages",
    ]
    resources = [for app in var.apps : "arn:${local.partition}:ecr:${local.region}:${local.account}:repository/${var.project}-${app}"]
  }
  statement {
    sid       = "TaskDefinitions"
    actions   = ["ecs:RegisterTaskDefinition", "ecs:DescribeTaskDefinition"]
    resources = ["*"]
  }
  statement {
    sid       = "OwnServices"
    actions   = ["ecs:DescribeServices", "ecs:UpdateService"]
    resources = ["arn:${local.partition}:ecs:${local.region}:${local.account}:service/${var.project}-${each.key}/*"]
  }
  statement {
    sid       = "MigrationTask"
    actions   = ["ecs:RunTask"]
    resources = ["arn:${local.partition}:ecs:${local.region}:${local.account}:task-definition/${var.project}-${each.key}-*:*"]
    condition {
      test     = "ArnEquals"
      variable = "ecs:cluster"
      values   = ["arn:${local.partition}:ecs:${local.region}:${local.account}:cluster/${var.project}-${each.key}"]
    }
  }
  statement {
    sid       = "OwnTasks"
    actions   = ["ecs:DescribeTasks"]
    resources = ["arn:${local.partition}:ecs:${local.region}:${local.account}:task/${var.project}-${each.key}/*"]
  }
  statement {
    sid       = "PassTheTaskRoles"
    actions   = ["iam:PassRole"]
    resources = ["arn:${local.partition}:iam::${local.account}:role/${var.project}-${each.key}-*"]
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ecs-tasks.amazonaws.com"]
    }
  }
  statement {
    sid     = "SnapshotBeforeMigrating"
    actions = ["rds:CreateDBSnapshot"]
    resources = [
      "arn:${local.partition}:rds:${local.region}:${local.account}:db:${var.project}-${each.key}",
      # the workflow names its snapshots pre-deploy-<sha>-<run>
      "arn:${local.partition}:rds:${local.region}:${local.account}:snapshot:pre-deploy-*",
    ]
  }
  statement {
    sid       = "WaitForTheSnapshot"
    actions   = ["rds:DescribeDBSnapshots"]
    resources = ["*"]
  }
}

resource "aws_iam_role" "deploy" {
  for_each = toset(var.environments)

  name               = "${var.project}-deploy-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.trust["deploy-${each.key}"].json
}

resource "aws_iam_role_policy" "deploy" {
  for_each = aws_iam_role.deploy

  name   = "deploy"
  role   = each.value.id
  policy = data.aws_iam_policy_document.deploy[each.key].json
}
