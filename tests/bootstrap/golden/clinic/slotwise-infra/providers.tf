# Every resource carries App and Environment: the deploy finds the servers by them, and each environment's
# permissions boundary (bootstrap/) denies its roles any resource tagged with another environment.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      App         = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
