# One root module for every environment (layout A1, ADR 0025): env/<env>.tfvars sets what differs.
data "aws_caller_identity" "current" {}

data "aws_partition" "current" {}

locals {
  name    = "${var.project}-${var.environment}"
  is_prod = var.environment == "production"
  # The permissions boundary bootstrap/ made for this environment. The apply role may create a role only with it.
  permissions_boundary = coalesce(var.iam_permissions_boundary_arn, "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:policy/${var.project}-tf-apply-boundary-${var.environment}")
}

data "aws_availability_zones" "available" {
  state = "available"
}

# Two availability zones: public subnets for the load balancer, private ones for the app, and database subnets.
module "network" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "6.9.0"

  name = local.name
  cidr = "10.0.0.0/16"
  azs  = slice(data.aws_availability_zones.available.names, 0, 2)

  public_subnets   = ["10.0.0.0/24", "10.0.1.0/24"]
  private_subnets  = ["10.0.10.0/24", "10.0.11.0/24"]
  database_subnets = ["10.0.20.0/24", "10.0.21.0/24"]

  # The app runs in private subnets and reaches the internet through NAT: one gateway outside production, one per zone in production.
  enable_nat_gateway     = true
  single_nat_gateway     = !local.is_prod
  one_nat_gateway_per_az = local.is_prod

  create_database_subnet_group = true
  enable_dns_hostnames         = true
}

# Each app's image repository, <project>-<app>, is shared by every environment so one image is promoted from
# staging to production; bootstrap/ creates them. This root only reads them.
data "aws_ecr_repository" "app" {
  for_each = var.apps
  name     = "${var.project}-${each.key}"
}
