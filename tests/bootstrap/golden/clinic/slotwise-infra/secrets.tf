# F7 = AWS Secrets Manager: one secret per app and name in var.app_secret_names, created EMPTY. A person sets each
# value, so values never reach git or this state:
#   aws secretsmanager put-secret-value --secret-id <project>/<env>/<app>/<NAME> --secret-string '...'
# Each app gets its own secrets as environment variables (the compute file wires them in). On EC2 that split is the
# server's: its role may read every app's secrets and writes each app's into that app's env file, so the apps share
# one trust boundary there; ECS gives each task only its own.
locals {
  app_secret_list = merge([
    for app, names in var.app_secret_names : { for name in names : "${app}/${name}" => { app = app, name = name } }
  ]...)
}

# AWS keys (aws/secretsmanager) encrypt these. A customer-managed KMS key adds its own policy and a monthly cost per
# key, and the server reads them through its role either way: record the choice in an ADR to change it.
# nosemgrep: terraform.aws.security.aws-secretsmanager-secret-unencrypted.aws-secretsmanager-secret-unencrypted
resource "aws_secretsmanager_secret" "app" {
  for_each = local.app_secret_list

  name                    = "${var.project}/${var.environment}/${each.key}"
  recovery_window_in_days = local.is_prod ? 30 : 0
}
