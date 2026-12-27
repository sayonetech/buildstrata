# The bootstrap root: applied once, by a person with admin rights, with local state; then
# `make bootstrap-migrate` moves its state into the bucket it created (README.md here).
terraform {
  required_version = ">= 1.11.1, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      App       = var.project
      ManagedBy = "terraform"
    }
  }
}
