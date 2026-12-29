# F15: a monthly cost budget for this environment, with alerts at 80% and 100% of var.monthly_budget_usd.
# Costs are matched by the `Environment` tag that every resource gets (default_tags in providers.tf).
# TODO: activate `Environment` as a cost allocation tag in the Billing console once (the README's first steps), or
# the filter matches nothing and the budget never alerts.
resource "aws_budgets_budget" "monthly" {
  count = length(var.budget_alert_emails) > 0 ? 1 : 0

  name         = "${local.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:Environment$%s", var.environment)]
  }

  dynamic "notification" {
    for_each = [80, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = var.budget_alert_emails
    }
  }
}
