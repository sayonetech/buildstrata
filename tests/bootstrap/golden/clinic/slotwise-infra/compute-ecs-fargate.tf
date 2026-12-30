# F3 = Containers (ECS Fargate): per app, a load balancer in the public subnets and a Fargate service in the private
# subnets, its image from the app's ECR repository and its secrets from Secrets Manager.
# The deploy workflow (deploy.yml in the app repos) finds these by name: the cluster <project>-<env> (ECS_CLUSTER), the
# service <project>-<app>, its container <app>. It replaces the task definition with each release, so Terraform
# ignores later changes to it; app_image_tag only sets the first one. Until the first deploy pushes an image, the
# tasks cannot start: the service waits for it.
locals {
  app_security_group_ids = [for sg in aws_security_group.app : sg.id]
}

# Trivy reads these inside the module: the load balancer is public by design (AVD-AWS-0053), and plain HTTP until
# the domain and certificate exist (AVD-AWS-0054, the TODO below).
#trivy:ignore:AVD-AWS-0053
#trivy:ignore:AVD-AWS-0054
module "alb" {
  source   = "terraform-aws-modules/alb/aws"
  version  = "10.5.1"
  for_each = var.apps

  name    = substr("${local.name}-${each.key}", 0, 32)
  vpc_id  = module.network.vpc_id
  subnets = module.network.public_subnets

  enable_deletion_protection = local.is_prod
  drop_invalid_header_fields = true

  security_group_ingress_rules = {
    #trivy:ignore:AVD-AWS-0107 the public load balancer
    http = { from_port = 80, to_port = 80, ip_protocol = "tcp", cidr_ipv4 = "0.0.0.0/0", description = "HTTP" }
  }
  security_group_egress_rules = {
    vpc = { ip_protocol = "-1", cidr_ipv4 = module.network.vpc_cidr_block, description = "To the app" }
  }

  # TODO: HTTPS. Once var.domain_name is set (A16), add the ACM certificate (dns.tf), a 443 listener that forwards
  # to "app", and turn this listener into a redirect to HTTPS.
  listeners = {
    #trivy:ignore:AVD-AWS-0054 plain HTTP until the domain and certificate exist (TODO above)
    http = {
      port     = 80
      protocol = "HTTP"
      forward  = { target_group_key = "app" }
    }
  }

  target_groups = {
    app = {
      backend_protocol  = "HTTP"
      backend_port      = each.value.port
      target_type       = "ip"
      create_attachment = false # ECS registers the tasks
      health_check = {
        enabled = true
        path    = each.value.health_path
        matcher = "200"
      }
    }
  }
}

module "cluster" {
  source  = "terraform-aws-modules/ecs/aws//modules/cluster"
  version = "7.9.0"

  name                        = local.name
  create_cloudwatch_log_group = false

  infrastructure_iam_role_permissions_boundary = local.permissions_boundary
  node_iam_role_permissions_boundary           = local.permissions_boundary
  task_exec_iam_role_permissions_boundary      = local.permissions_boundary
}

module "service" {
  source   = "terraform-aws-modules/ecs/aws//modules/service"
  version  = "7.9.0"
  for_each = var.apps

  name        = "${var.project}-${each.key}"
  family      = "${local.name}-${each.key}"
  cluster_arn = module.cluster.arn

  # IAM names are account-wide: every role carries the environment, under <project>-<env>-, and the boundary
  iam_role_name                                = "${local.name}-${each.key}-service"
  task_exec_iam_role_name                      = "${local.name}-${each.key}-exec"
  tasks_iam_role_name                          = "${local.name}-${each.key}-task"
  infrastructure_iam_role_name                 = "${local.name}-${each.key}-infra"
  iam_role_permissions_boundary                = local.permissions_boundary
  infrastructure_iam_role_permissions_boundary = local.permissions_boundary
  task_exec_iam_role_permissions_boundary      = local.permissions_boundary
  tasks_iam_role_permissions_boundary          = local.permissions_boundary

  cpu    = 512
  memory = 1024

  # the deploy workflow owns the task definition after the first apply, and rolls a failed release back
  ignore_task_definition_changes = true
  deployment_circuit_breaker = {
    enable   = true
    rollback = true
  }

  runtime_platform = {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }

  container_definitions = {
    (each.key) = {
      image     = "${data.aws_ecr_repository.app[each.key].repository_url}:${coalesce(var.app_image_tag, "not-deployed-yet")}"
      essential = true
      portMappings = [{
        name          = each.key
        containerPort = each.value.port
        protocol      = "tcp"
      }]
      readonlyRootFilesystem = false
      environment = [
        { name = "DB_HOST", value = module.db.db_instance_address },
        { name = "DB_PORT", value = tostring(module.db.db_instance_port) },
        { name = "DB_NAME", value = module.db.db_instance_name },
        { name = "DB_USER", value = module.db.db_instance_username },
      ]
      # TODO: the app reads DATABASE_URL; build it from DB_* at start, or change the app to read these.
      secrets = concat(
        [for key, secret in aws_secretsmanager_secret.app : { name = local.app_secret_list[key].name, valueFrom = secret.arn } if local.app_secret_list[key].app == each.key],
        [{ name = "DB_PASSWORD", valueFrom = "${module.db.db_instance_master_user_secret_arn}:password::" }]
      )
      enable_cloudwatch_logging              = true
      cloudwatch_log_group_name              = "/${var.project}/${var.environment}/${each.key}"
      cloudwatch_log_group_retention_in_days = var.log_retention_days
    }
  }

  task_exec_secret_arns = concat(
    [for secret in aws_secretsmanager_secret.app : secret.arn],
    [module.db.db_instance_master_user_secret_arn]
  )

  load_balancer = {
    app = {
      target_group_arn = module.alb[each.key].target_groups["app"].arn
      container_name   = each.key
      container_port   = each.value.port
    }
  }

  subnet_ids            = module.network.private_subnets
  create_security_group = false
  security_group_ids    = [aws_security_group.app[each.key].id]
}

# Each app's tasks have their own security group, made here rather than in the service module, so the database can
# let them in without a dependency cycle (the service reads the database's address).
resource "aws_security_group" "app" {
  for_each    = var.apps
  name_prefix = "${local.name}-${each.key}-"
  description = "The ${local.name} ${each.key} tasks"
  vpc_id      = module.network.vpc_id

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_vpc_security_group_ingress_rule" "app_from_alb" {
  for_each                     = var.apps
  security_group_id            = aws_security_group.app[each.key].id
  from_port                    = each.value.port
  to_port                      = each.value.port
  ip_protocol                  = "tcp"
  referenced_security_group_id = module.alb[each.key].security_group_id
  description                  = "From the load balancer"
}

#trivy:ignore:AVD-AWS-0104 the tasks reach ECR, Secrets Manager and third-party APIs through NAT
resource "aws_vpc_security_group_egress_rule" "app_out" {
  for_each          = var.apps
  security_group_id = aws_security_group.app[each.key].id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
  description       = "Out through NAT"
}
