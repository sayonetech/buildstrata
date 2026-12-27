# TODO: fill these in before `make bootstrap` (variables.tf says where each comes from).
github_owner    = ""
github_owner_id = ""
github_repo     = "slotwise-infra"
github_repo_id  = ""

# TODO: the app repos whose deploy workflows use the deploy identities, like [{ repo = "<name>", repo_id = "<id>" }]
# (same owner; gh api repos/<owner>/<repo> --jq .id). Empty: this repo.
deploy_repos = []

# TODO: the environments whose <env>-migrations GitHub environment
# the deploy identity trusts, like ["production"]. Give each such environment required reviewers and a deployment-branch
# rule first. Not needed while migrations run without an approval.
migration_approval_environments = []
