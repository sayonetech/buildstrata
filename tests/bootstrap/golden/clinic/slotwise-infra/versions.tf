# Pinned by Buildstrata (data/infra.yaml); `make lock` refreshes .terraform.lock.hcl after a change here.
terraform {
  required_version = ">= 1.11.1, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # Partial configuration: env/<env>.s3.tfbackend fills it in (make init ENV=<env>).
  backend "s3" {}
}
