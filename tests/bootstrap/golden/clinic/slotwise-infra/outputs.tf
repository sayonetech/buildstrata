output "app_urls" {
  description = "Where each app answers (HTTP until the HTTPS listener exists): APP_URL / WEB_URL of the deploy workflow."
  value       = { for app, lb in module.alb : app => "http://${lb.dns_name}" }
}

output "ecs_cluster" {
  description = "The GitHub environment variable ECS_CLUSTER of the deploy workflow."
  value       = module.cluster.name
}

output "ecr_repository_urls" {
  description = "Where the deploy workflow pushes each app's image (bootstrap/ made them)."
  value       = { for app, repo in data.aws_ecr_repository.app : app => repo.repository_url }
}

output "app_security_group_ids" {
  description = "The apps' security groups: let them into anything new the apps reach (a cache, a queue)."
  value       = local.app_security_group_ids
}

output "db_endpoint" {
  description = "The database host and port."
  value       = module.db.db_instance_endpoint
}

output "db_instance_id" {
  description = "The GitHub environment variable DB_INSTANCE_ID of the deploy workflow (snapshotted before migrations)."
  value       = module.db.db_instance_identifier
}

output "db_secret_arn" {
  description = "The ARN of the RDS-managed secret with the master password (never the value)."
  value       = module.db.db_instance_master_user_secret_arn
}
