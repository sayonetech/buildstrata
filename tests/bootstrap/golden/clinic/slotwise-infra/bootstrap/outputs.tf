output "state_bucket" {
  description = "Put this in env/*.s3.tfbackend in place of slotwise-tfstate-CHANGE_ME."
  value       = module.state_bucket.s3_bucket_id
}

output "pr_plan_role_arns" {
  description = "GitHub repo variable AWS_PLAN_ROLE_ARNS: this JSON, as it is."
  value       = jsonencode({ for env in local.pr_plannable : env => aws_iam_role.plan[env].arn })
}

output "production_plan_role_arn" {
  description = "GitHub production environment variable AWS_PLAN_ROLE_ARN (empty when there is no production)."
  value       = contains(var.environments, "production") ? aws_iam_role.plan["production"].arn : ""
}

output "apply_role_arns" {
  description = "GitHub environment variable AWS_APPLY_ROLE_ARN, one per environment."
  value       = { for env, role in aws_iam_role.apply : env => role.arn }
}

output "deploy_role_arns" {
  description = "GitHub environment variable AWS_ROLE_ARN of the app repos' deploy workflows, one per environment."
  value       = { for env, role in aws_iam_role.deploy : env => role.arn }
}

output "ecr_repository_urls" {
  description = "Where the deploy workflows push each app's image (one repository per app, every environment)."
  value       = { for app, repo in module.ecr : app => repo.repository_url }
}
