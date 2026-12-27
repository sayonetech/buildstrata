variable "project" {
  description = "Short name used in every resource name."
  type        = string
  default     = "slotwise"
}

variable "region" {
  description = "Region of the state bucket (F9 India)."
  type        = string
  default     = "ap-south-1"
}

variable "environments" {
  description = "One plan, apply and deploy role per environment (F4); the names are the GitHub environments'."
  type        = list(string)
  default     = ["dev", "staging", "production"]
}

variable "apps" {
  description = "The apps the deploy workflows deploy (deploy.yml in the app repos): one image repository each, <project>-<app>, shared by every environment."
  type        = list(string)
  default     = ["backend", "web"]
}

variable "image_count" {
  description = "How many images each repository keeps (older ones expire); enough to roll back."
  type        = number
  default     = 30
}

# The repo whose workflows may use the roles, by name AND by its immutable ids: GitHub puts both in the OIDC
# token's subject for repos created after 2026-07-15, so a renamed or re-created repo cannot take over the roles.
# Read the ids with: gh api repos/<owner>/<repo> --jq '.owner.id, .id'
variable "github_owner" {
  description = "The GitHub organisation or user that owns the repo."
  type        = string
}

variable "github_owner_id" {
  description = "The owner's numeric id (gh api repos/<owner>/<repo> --jq .owner.id)."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "github_owner_id is the owner's numeric id; see the comment above."
  }
}

variable "github_repo" {
  description = "The repo name."
  type        = string
}

variable "github_repo_id" {
  description = "The repo's numeric id (gh api repos/<owner>/<repo> --jq .id)."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+$", var.github_repo_id))
    error_message = "github_repo_id is the repo's numeric id; see the comment above."
  }
}

variable "deploy_repos" {
  description = "The repos whose deploy workflows use the deploy identities (the app repos), by name and numeric id. Empty: this repo."
  type = list(object({
    repo    = string
    repo_id = string
  }))
  default = []

  validation {
    condition     = alltrue([for r in var.deploy_repos : can(regex("^[0-9]+$", r.repo_id))])
    error_message = "Each repo_id is the repo's numeric id (gh api repos/<owner>/<repo> --jq .id)."
  }
}

variable "migration_approval_environments" {
  description = "Environments whose deploy identity also trusts <env>-migrations, the GitHub environment where the deploy workflow's migration job waits for an approval (N6). List one only after that environment has required reviewers and a deployment-branch rule: otherwise a workflow could take the deploy identity there without the approval."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for env in var.migration_approval_environments : contains(var.environments, env)])
    error_message = "Each entry must be one of the environments."
  }
}
