variable "project" {
  description = "Short name used in every resource name."
  type        = string
  default     = "slotwise"
}

variable "environment" {
  description = "Which environment this state is (F4). Set in env/<env>.tfvars."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "production"], var.environment)
    error_message = "environment must be one of: dev staging production."
  }
}

variable "iam_permissions_boundary_arn" {
  description = "The boundary every IAM role here carries. Empty: the one bootstrap/ made for this environment."
  type        = string
  default     = ""
}

variable "region" {
  description = "Primary region (F9 India)."
  type        = string
  default     = "ap-south-1"
}

variable "apps" {
  description = "The apps the deploy workflows deploy (deploy.yml in the app repos), by name: the port each listens on and its health check."
  type = map(object({
    port        = number
    health_path = string
  }))
  default = {
    backend = { port = 8000, health_path = "/healthz" }
    web     = { port = 3000, health_path = "/healthz" }
  }
}

variable "app_image_tag" {
  description = "The image tag the first apply starts (a git SHA the deploy workflow pushed). After that the deploy workflow sets it."
  type        = string
  default     = ""
}

variable "db_engine_version" {
  description = "Database engine version (D3 PostgreSQL)."
  type        = string
  default     = "18"
}

variable "db_instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "backup_retention_days" {
  description = "Days of automated backups and point-in-time restore (K4)."
  type        = number
  default     = 7
}

variable "log_retention_days" {
  description = "Days the logs are kept (F14)."
  type        = number
  default     = 30
}

variable "monthly_budget_usd" {
  description = "Monthly cost budget in USD (F15); alerts at 80% and 100%."
  type        = number
}

variable "budget_alert_emails" {
  description = "Who gets the budget alerts. No budget is created while this is empty."
  type        = list(string)
  default     = []
}

variable "app_secret_names" {
  description = "Each app's secrets, by app: one secret per name, created empty; a person sets each value (never in git or state). An app gets only its own."
  type        = map(list(string))
  # TODO: one entry per secret in each app's .env.example (API keys, signing keys).
  default = {
    backend = ["APP_SECRET_KEY"]
    web     = []
  }
}

# tflint-ignore: terraform_unused_declarations # read once dns.tf is set up (A16)
variable "domain_name" {
  description = "The app's domain (A16). Empty: no DNS or certificate yet (dns.tf)."
  type        = string
  default     = ""
}
