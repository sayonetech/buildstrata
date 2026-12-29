# D3 = PostgreSQL: one RDS instance in the database subnets, reachable only from the app.
# RDS keeps the master password in Secrets Manager (manage_master_user_password), so it is never in this state.
# K4: 7 days of automated backups with point-in-time restore.
# docs/runbooks/restore.md has the restore steps.
resource "aws_security_group" "db" {
  name_prefix = "${local.name}-db-"
  description = "The ${local.name} database: the app only"
  vpc_id      = module.network.vpc_id

  ingress {
    description     = "From the app"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = local.app_security_group_ids
  }

  lifecycle {
    create_before_destroy = true
  }
}

module "db" {
  source  = "terraform-aws-modules/rds/aws"
  version = "7.2.2"

  identifier           = local.name
  engine               = "postgres"
  engine_version       = var.db_engine_version
  family               = "postgres18"
  major_engine_version = var.db_engine_version
  instance_class       = var.db_instance_class

  allocated_storage     = 20
  max_allocated_storage = 100
  storage_encrypted     = true

  db_name                     = replace(var.project, "-", "_")
  username                    = "app"
  port                        = 5432
  manage_master_user_password = true

  multi_az               = local.is_prod
  db_subnet_group_name   = module.network.database_subnet_group_name
  vpc_security_group_ids = [aws_security_group.db.id]

  backup_retention_period          = var.backup_retention_days
  backup_window                    = "03:00-04:00"
  maintenance_window               = "Sun:04:30-Sun:05:30"
  deletion_protection              = local.is_prod
  skip_final_snapshot              = !local.is_prod
  final_snapshot_identifier_prefix = "${local.name}-final"
  copy_tags_to_snapshot            = true

  performance_insights_enabled        = true
  iam_database_authentication_enabled = true
}
