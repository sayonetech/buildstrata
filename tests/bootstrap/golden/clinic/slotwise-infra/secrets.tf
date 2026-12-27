# F7 = AWS Secrets Manager: one secret per name in var.app_secret_names, created EMPTY. A person sets each value,
# so values never reach git or this state:
#   aws secretsmanager put-secret-value --secret-id <project>/<env>/<NAME> --secret-string '...'
# The app reads them as environment variables (the compute file wires them in).
resource "aws_secretsmanager_secret" "app" {
  for_each = toset(var.app_secret_names)

  name                    = "${var.project}/${var.environment}/${each.key}"
  recovery_window_in_days = local.is_prod ? 30 : 0
}
