# What Terraform / OpenTofu starter should Buildstrata generate for the infra?
Date: 2026-12-27   Needs: when F1 = Terraform or OpenTofu, the project gets real infrastructure code, not only docs. It is created in the infra repo (B2 = several repos) or in `infra/` beside `apps/` (single-repo monorepo). The code follows F2 cloud, F3 compute, F4 environments, F7 secrets, F9 region, F14 log retention, F15 budget and K4 backups. A developer runs `make plan ENV=dev` the first day. CI checks it on every PR and deploys with OIDC, with no long-lived cloud keys. Versions are pinned and refreshed by a maintainer, like the base images (ADR 0011) and the CLI pins (ADR 0017). Patient or personal data stays in the F9 country, and that includes the backup copy (K4).

Research note, 2026-12-27. Every fact below gives its source and "seen 2026-12-27". Version and release data was read from the GitHub REST API with `gh api repos/<owner>/<repo>/releases/latest`. Action SHAs were read with `gh api repos/<owner>/<repo>/commits/<tag>`. Module constraints were read from each module's `versions.tf` at the pinned tag. Nothing was installed or applied.

## Questions this note answers

The questions in `data/questionnaire.yaml` whose `drives` mention Terraform:

| id | Question | Options (copied) | Default | `drives` |
|---|---|---|---|---|
| F1 | How is infra managed? | Manual (console), Terraform, OpenTofu, Pulumi, AWS CDK, Bicep | Terraform | Infra repo, terraform skills, infra agent |
| F2 | Cloud | AWS, GCP, Azure, Vercel / Netlify + managed DB, DigitalOcean, On-prem | AWS | Provider modules, cloud MCP/skills |
| F3 | Compute | Containers (ECS Fargate / Cloud Run / ACA), VMs with Docker (EC2 + Caddy), Kubernetes (EKS / GKE / AKS), Serverless functions, PaaS (App Runner / App Service) | VMs with Docker (EC2 + Caddy) | Dockerfiles, deploy pipeline |
| F4 | Environments | dev + prod, dev + staging + prod, dev + QA + staging + prod, + preview env per PR | dev + staging + prod | Terraform workspaces, CI stages |
| F9 | Region / data residency | India, US, EU, Multi-region | India | Region vars, compliance notes |
| F14 | Log destination and retention | CloudWatch Logs (30 days), Grafana Loki, Datadog, Better Stack, ELK / OpenSearch | CloudWatch Logs (30 days) | Log shipping config, retention policy in Terraform |
| F15 | Cloud cost budget | Monthly budget with alerts at 80% and 100%, No budget alerts | Monthly budget with alerts at 80% and 100% | Budget and alerts in Terraform, amount from the estimate / client |
| K3 | (default, not asked) | | | Health endpoints, uptime checks, alert rules, backup jobs in Terraform |
| K4 | Backups and disaster recovery | Daily backups, 7-day point-in-time restore, restore test each quarter (lose at most 24 h, back in 4 h); 30-day point-in-time restore + copy in a second region (lose at most 15 min, back in 1 h) | the first | Backup settings in Terraform, restore runbook, restore test reminder |
| A16 | (DNS / domain) | | Partly | DNS and certificate setup in Terraform, handover checklist |
| I10 | (default, not asked) | | | Branch rules set through gh / Terraform, CODEOWNERS file |

Source: `data/questionnaire.yaml` lines 1113-1241, 1672-1674, 1806-1817 and 196-198 (read 2026-12-27).

Today `skills/bootstrap` writes no `.tf` file. The sample infra repo (`tests/bootstrap/golden/clinic/slotwise-infra/`) has only docs, a Makefile without Terraform targets and a generic CI file. `defaults/plugins.yaml` line 657 already installs the HashiCorp agent skills (`terraform-style-guide`, `terraform-test`, ...) when F1 is Terraform or OpenTofu, so Claude has the skills but no code to work on.

## Options

### A. Repository layout for dev / staging / prod

| Option | How it works | Gains | Costs |
|---|---|---|---|
| A1. One root module, one `.tfvars` and one backend file per environment (recommended) | `infra/main.tf` calls `modules/app`. Each environment has `env/<env>.tfvars` and `env/<env>.<backend>.tfbackend`. `make plan ENV=staging` runs `init -reconfigure -backend-config=env/staging.s3.tfbackend`, then `plan -var-file=env/staging.tfvars` | Every environment runs the same code, so they cannot drift apart. Each environment has its own state object, which can sit in its own account later. One set of files for Claude to read | The Makefile has to pair the right backend with the right vars (one `ENV` variable does it). Switching environment needs `init -reconfigure` (a few seconds) |
| A2. One folder per environment (`envs/dev/`, `envs/prod/`), each a root module that calls shared modules | The layout most often shown in blog posts | Each environment can differ on purpose | `main.tf`, `providers.tf` and `backend.tf` are copied three or four times, so environments drift. More files to keep in step |
| A3. CLI workspaces (`terraform workspace select prod`) | One root module and one backend. State is stored under `env:/<workspace>/` | Fewest files | HashiCorp says CLI workspaces "use the same backend, so they are not a suitable isolation mechanism" when environments need separate credentials or access controls ([CLI workspaces](https://developer.hashicorp.com/terraform/cli/workspaces#when-not-to-use-multiple-workspaces), seen 2026-12-27). Prod and dev share one bucket and one role. The selected workspace is invisible in a PR diff |

F4's `drives` says "Terraform workspaces". This note recommends A1, so that text should become "One tfvars and backend file per environment, CI stages" when the ADR is accepted.

### B. Engine: Terraform or OpenTofu

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| Terraform 1.17.3 | Latest stable release v1.17.3, 2026-12-02. v1.17.0 came out 2026-10-21, and 1.16.x still gets patches (v1.16.7, 2026-10-22) ([releases](https://github.com/hashicorp/terraform/releases), seen 2026-12-27) | Business Source License 1.1 from 1.6.0 on. Licensor IBM. "You may make production use of the Licensed Work, provided Your use does not include offering the Licensed Work to third parties on a hosted or embedded basis in order to compete with IBM Corp.'s paid version(s)" ([LICENSE](https://github.com/hashicorp/terraform/blob/main/LICENSE), seen 2026-12-27) | Yes, releases about every 2-3 weeks |
| OpenTofu 1.13.13 | Latest v1.13.13, 2026-12-22. 1.12.x is patched in parallel (v1.12.15, same day) ([releases](https://github.com/opentofu/opentofu/releases), seen 2026-12-27). Native S3 locking with `use_lockfile` since 1.10 ([what's new 1.10](https://opentofu.org/docs/v1.10/intro/whats-new/), seen 2026-12-27). Ephemeral resources and write-only attributes since 1.11 ([what's new 1.11](https://opentofu.org/docs/v1.11/intro/whats-new/), seen 2026-12-27). The RDS module needs write-only attributes (see C) | MPL-2.0 ([repo](https://github.com/opentofu/opentofu), seen 2026-12-27) | Yes, weekly patch releases in December 2026 |

What the BSL means for Buildstrata: Buildstrata does not ship or embed the Terraform binary. It writes HCL and a Makefile that calls whichever binary the user has. A team building its own product or a client project is using Terraform in production, which the grant allows. Only a team building a hosted Terraform service that competes with IBM's paid offering is outside it. The generated code is plain HCL that runs on both engines, so the F1 answer only changes the binary name (`terraform` or `tofu`), the setup action and the pinned version. Keep Terraform as the house default (`defaults/house-defaults.yaml` line 17, `F1: "Terraform"`). The README of the generated infra should give the licence line and say that `tofu` is a drop-in choice.

### C. Modules per cloud

All versions are the latest GitHub release. "Needs" is copied from the module's `versions.tf` at that tag (seen 2026-12-27).

| Module | Version (release date) | Needs | Licence | Use |
|---|---|---|---|---|
| hashicorp/aws provider | v6.75.0 (2026-12-03) | | MPL-2.0 | All AWS |
| hashicorp/google provider | v8.12.0 (2026-11-17) | | MPL-2.0 | All GCP |
| hashicorp/azurerm provider | v5.16.0 (2026-12-03) | | MPL-2.0 | All Azure |
| hashicorp/random provider | v3.9.1 (2026-09-11) | | MPL-2.0 | Name suffixes |
| terraform-aws-modules/vpc/aws | 6.9.0 (2026-11-25) | TF >= 1.0, aws >= 6.28 | Apache-2.0 | Network |
| terraform-aws-modules/rds/aws | 7.2.2 (2026-09-18) | TF >= 1.11.1, aws >= 6.28. Uses `password_wo` (write-only), and has the submodule `db_instance_automated_backups_replication` | Apache-2.0 | PostgreSQL / MySQL |
| terraform-aws-modules/ecs/aws | 7.9.0 (2026-12-11) | TF >= 1.5.7, aws >= 6.71 | Apache-2.0 | Fargate cluster and service |
| terraform-aws-modules/alb/aws | 10.5.1 (2026-08-26) | TF >= 1.5.7, aws >= 6.28 | Apache-2.0 | Load balancer for Fargate |
| terraform-aws-modules/ecr/aws | 3.2.1 (2026-08-26) | TF >= 1.5.7, aws >= 6.28 | Apache-2.0 | Image registry |
| terraform-aws-modules/ec2-instance/aws | 6.4.1 (2026-09-18) | TF >= 1.5.7, aws >= 6.37 | Apache-2.0 | EC2 + Docker + Caddy |
| terraform-aws-modules/eks/aws | 21.31.0 (2026-12-22) | TF >= 1.5.7, aws >= 6.59 | Apache-2.0 | EKS |
| terraform-aws-modules/lambda/aws | 8.13.4 (2026-12-07) | TF >= 1.5.7, aws >= 6.28 | Apache-2.0 | Functions |
| terraform-aws-modules/apigateway-v2/aws | 6.1.1 (2026-08-26) | (not read) | Apache-2.0 | HTTP API in front of Lambda |
| terraform-aws-modules/s3-bucket/aws | 5.18.0 (2026-11-17) | TF >= 1.5.7, aws >= 6.44 | Apache-2.0 | State bucket (bootstrap), uploads |
| terraform-aws-modules/secrets-manager/aws | 2.2.0 (2026-09-28) | TF >= 1.11, aws >= 6.28 | Apache-2.0 | App secrets (optional, see Recommendation) |
| terraform-aws-modules/iam/aws | 6.12.0 (2026-12-01) | (not read) | Apache-2.0 | GitHub OIDC provider and roles |
| terraform-aws-modules/app-runner/aws | 1.2.4 (2026-11-17) | aws >= 4.51 | Apache-2.0 | Not used, see Finding 3 |
| GoogleCloudPlatform/cloud-run/google (submodule `v2`) | 0.36.0 (2026-12-08) | (not read) | Apache-2.0 | Cloud Run |
| terraform-google-modules/sql-db/google (submodules `postgresql`, `mysql`) | 28.4.0 (2026-11-19) | (not read) | Apache-2.0 | Cloud SQL |
| terraform-google-modules/network/google | 18.4.0 (2026-12-11) | (not read) | Apache-2.0 | VPC |
| Azure/avm-res-app-containerapp/azurerm | 0.10.0 (2026-11-17) | (not read) | MIT | Container Apps |
| Azure/avm-res-dbforpostgresql-flexibleserver/azurerm | 0.3.0 (2026-11-17) | (not read) | MIT | Flexible Server |
| Azure/avm-res-network-virtualnetwork/azurerm | 0.23.0 (2026-11-04) | (not read) | MIT | VNet |

Sources: the `releases/latest` and `contents/versions.tf?ref=<tag>` endpoints of each repo under https://github.com/terraform-aws-modules, https://github.com/terraform-google-modules, https://github.com/GoogleCloudPlatform/terraform-google-cloud-run and https://github.com/Azure (seen 2026-12-27). terraform-aws-security-group reports `NOASSERTION` to the API, but its LICENSE file is Apache-2.0 ([LICENSE](https://github.com/terraform-aws-modules/terraform-aws-security-group/blob/master/LICENSE), seen 2026-12-27). The starter writes plain `aws_security_group` resources anyway.

The Azure Verified Modules are still 0.x, so their inputs can change in any minor release. That is one reason Azure gets a lighter starter.

### D. Config scanner in CI

| Option | Facts | Licence | Maintained? |
|---|---|---|---|
| TFLint v0.66.0 + rulesets (recommended, always) | tflint v0.66.0 (2026-11-08); tflint-ruleset-terraform v0.17.0 (2026-11-04); -aws v0.50.0 (2026-10-23); -google v0.41.0 (2026-10-25); -azurerm v0.33.0 (2026-10-25) | MPL-2.0 (all five) | Yes |
| Trivy config scan v0.77.0 via aquasecurity/trivy-action v0.36.0 (recommended) | Trivy v0.77.0 (2026-12-01). The action's latest release is v0.36.0 (2026-04-22). Trivy took over tfsec's checks | Apache-2.0 | Yes |
| Checkov 3.4.16 | Latest 3.4.16 (2026-12-23). The checkov-action repo's latest *GitHub release* is v12.1347.0 from 2022-03-09, so its releases page looks stale | Apache-2.0 | Checkov itself yes; the action's releases were not checked further |

Pick one scanner, not both. Trivy wins: one binary also scans images and dependencies, and its action is released with the scanner. Checkov is the runner-up. Its rules are good, but the action's release history is harder to pin by SHA with confidence.

## Findings

### 1. State backends and the first bucket (bootstrap)

- S3: "This backend also supports state locking which can be enabled by setting the `use_lockfile` argument to `true`." "DynamoDB-based locking is deprecated and will be removed in a future minor version." `dynamodb_table` is marked Deprecated. HashiCorp "highly recommend[s]" bucket versioning ([S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3), seen 2026-12-27). So the starter needs no DynamoDB table.
- OpenTofu's S3 backend has the same `use_lockfile`, plus `lock_tags` ([OpenTofu S3 backend](https://opentofu.org/docs/language/settings/backends/s3/), seen 2026-12-27). One backend file works for both engines.
- GCS: "Stores the state as an object in a configurable prefix in a pre-existing bucket", and it supports state locking ([GCS backend](https://developer.hashicorp.com/terraform/language/backend/gcs), seen 2026-12-27). No extra lock resource is needed.
- azurerm: `use_azuread_auth = true` makes the backend use Entra ID instead of storage keys, and `use_oidc = true` turns on workload identity federation. `storage_account_name`, `container_name` and `key` can be passed with `-backend-config` ([azurerm backend](https://developer.hashicorp.com/terraform/language/backend/azurerm), seen 2026-12-27).
- Every backend needs its bucket or storage account to exist first ("pre-existing bucket"). So the starter has a small `bootstrap/` root module with **local** state. A human with admin rights applies it once. It creates the state bucket (versioning, encryption, public access blocked, TLS-only policy) and the CI identity (GitHub OIDC provider and the plan and apply roles). Its state is then moved into the bucket at key `bootstrap/terraform.tfstate` with `init -migrate-state`. This is the usual pattern: the alternative is clicking the bucket together in a console, which K-section runbooks cannot reproduce.

### 2. Workspaces are not the isolation tool

HashiCorp: CLI workspaces "use the same backend, so they are not a suitable isolation mechanism" for environments that need separate credentials and access controls ([CLI workspaces](https://developer.hashicorp.com/terraform/cli/workspaces), seen 2026-12-27). Prod should at least have its own state key and its own apply role, and later perhaps its own account. That rules out A3 and leads to A1.

### 3. AWS App Runner is closed to new customers

"AWS App Runner is no longer open to new customers." "After careful consideration, we decided to close AWS App Runner to new customers" ([availability change](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html), seen 2026-12-27). The date is "starting April 30, 2026" ([App Runner release notes](https://docs.aws.amazon.com/apprunner/latest/relnotes/welcome.html), seen 2026-12-27). The AWS provider tracks the removal in [hashicorp/terraform-provider-aws#47162](https://github.com/hashicorp/terraform-provider-aws/issues/47162) "[Service Removal] AWS App Runner (End of Support)" (seen 2026-12-27).

Consequence: for F2 = AWS, the F3 option "PaaS (App Runner / App Service)" must not produce App Runner code. A new account cannot create the service. The generator should fall back to the ECS Fargate starter and say so in the hosting ADR. The option text itself is out of date for AWS. Changing option text is a questionnaire decision, so it goes to the developer as a separate item, not into this note's recommendation. On Azure the option still means App Service, which is not affected.

### 4. RDS backups and the second region (K4)

- The RDS module 7.2.2 has a `db_instance_automated_backups_replication` submodule and passes `backup_retention_period` and `manage_master_user_password` through (`main.tf` at v7.2.2, seen 2026-12-27). `manage_master_user_password = true` means RDS keeps the master password in Secrets Manager and Terraform state never holds it.
- Source and destination pairs for cross-Region automated backups, copied from the AWS table ([Replicating automated backups](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReplicateBackups.html), seen 2026-12-27):
  - Asia Pacific (Mumbai) → Asia Pacific (Hyderabad), Asia Pacific (Singapore), US East (N. Virginia), US East (Ohio), US West (Oregon)
  - Asia Pacific (Hyderabad) → Asia Pacific (Mumbai)
  - US East (N. Virginia) → ... US East (Ohio), US West (N. California), US West (Oregon) (and others)
  - Europe (Frankfurt) → ... Europe (Ireland), Europe (London), Europe (Paris), Europe (Stockholm), Europe (Zurich) (and US regions)
- The same page says: "Automated backup replication isn't supported for Multi-AZ DB clusters. However, it is supported for Multi-AZ DB instance deployments." It also says "DB snapshot copy charges apply to the data transfer. After the DB snapshot is copied, standard charges apply to storage in the destination Region." So the second-region copy has a cost that a cost estimate must list.
- So India → ap-south-2 (Hyderabad) keeps the copy in India, which is what review item 23 asks for. The generator must never pick Singapore or a US region for F9 = India.

### 5. Region map for F9

| F9 | AWS primary → backup copy | GCP primary → backup location | Azure primary → paired region (geo-redundant backup) |
|---|---|---|---|
| India | ap-south-1 Mumbai → ap-south-2 Hyderabad (Finding 4) | asia-south1 Mumbai → asia-south2 Delhi | Central India → South India |
| US | us-east-1 N. Virginia → us-west-2 Oregon (Finding 4) | us-central1 → us-east1 (not verified) | East US 2 → Central US (not verified) |
| EU | eu-central-1 Frankfurt → eu-west-1 Ireland (Finding 4) | europe-west3 Frankfurt → europe-west1 Belgium (not verified) | West Europe → North Europe (not verified) |
| Multi-region | Not generated. The starter uses the F9 = US mapping as the first region and adds a TODO and a note in the hosting ADR: an active-active design needs its own ADR | same | same |

Sources:
- GCP: Cloud SQL lists `asia-south1` (Mumbai) and `asia-south2` (Delhi) as supported regions ([region availability](https://docs.cloud.google.com/sql/docs/mysql/region-availability-overview), seen 2026-12-27). With enhanced backups, backups can be stored "in a different region from your instance" ([Cloud SQL backups](https://docs.cloud.google.com/sql/docs/mysql/backup-recovery/backups), seen 2026-12-27).
- Azure India: "Central India | South India" and "South India | Central India" in the region pairs list ([region pairs](https://learn.microsoft.com/en-us/azure/reliability/regions-paired), seen 2026-12-27). Flexible Server shows Geo-Redundant backup ✅ for Central India and South India ([PostgreSQL flexible server overview](https://learn.microsoft.com/en-us/azure/postgresql/overview), seen 2026-12-27).

### 6. CI: checks, plan and apply with OIDC

- GitHub's AWS guide: the job needs `permissions: id-token: write`. That setting "does not give the workflow permission to modify or write to any resources". The job then assumes an IAM role whose trust policy names the GitHub OIDC provider ([OIDC in AWS](https://docs.github.com/actions/deployment/security-hardening-your-deployments/configuring-openid-connect-in-amazon-web-services), seen 2026-12-27; [aws-actions/configure-aws-credentials](https://github.com/aws-actions/configure-aws-credentials), seen 2026-12-27).
- Pinned action SHAs, resolved from each tag on 2026-12-27. `actions/checkout` matches the pin already in `templates/common/.github/workflows/ci.yml.tmpl` line 24.

| Action | Tag | Commit SHA | Licence |
|---|---|---|---|
| actions/checkout | v7.0.1 | 3d3c42e5aac5ba805825da76410c181273ba90b1 | MIT |
| hashicorp/setup-terraform | v4.0.1 | dfe3c3f87815947d99a8997f908cb6525fc44e9e | MPL-2.0 |
| opentofu/setup-opentofu | v2.0.2 | a1320f892987e89d278cc92dc5adc984fb93aca4 | MPL-2.0 |
| terraform-linters/setup-tflint | v6.3.2 | 6ffdbaa3be476b3431f7275c26966ef32ff60337 | MIT |
| aquasecurity/trivy-action | v0.36.0 | ed142fd0673e97e23eac54620cfb913e5ce36c25 | Apache-2.0 |
| aws-actions/configure-aws-credentials | v6.3.3 | 789683517d297d8e6dae7a179e3ab5483a61a739 | MIT |
| google-github-actions/auth | v3.1.0 | 9f7340860df7cdfaba9f643d21e26ff0024a5e77 | Apache-2.0 |
| azure/login | v3.1.1 | dd104cccd42cbd608de2c6d3d0c5822097a29b4e | MIT |

### 7. What else the questions ask for, and which resource does it

- F15 budget: `aws_budgets_budget` with two `notification` blocks (80 % and 100 %, ACTUAL), `google_billing_budget` (needs the billing account id, so it becomes a variable with a TODO), and `azurerm_consumption_budget_resource_group`. These are plain provider resources, so no module is needed. The amount comes from `var.monthly_budget_usd`, which the estimate fills.
- F14 = "CloudWatch Logs (30 days)": `aws_cloudwatch_log_group` with `retention_in_days = 30` for each service. The other F14 answers (Loki, Datadog, Better Stack, ELK) ship logs from the app, so the starter writes a TODO in `infra/README.md`, not code.
- F7 secrets: on AWS, RDS keeps its own password in Secrets Manager (Finding 4). App secrets are `aws_secretsmanager_secret` resources with **no** `secret_string`. Values are set by a person (`aws secretsmanager put-secret-value`), so they never reach state or git. GCP uses `google_secret_manager_secret`, Azure `azurerm_key_vault` + `azurerm_key_vault_secret` (TODO values).
- K3 uptime check: Route 53 health checks or CloudWatch Synthetics are possible. The observability choice (F8, default Sentry) has its own uptime monitors, so the starter only writes a TODO line that points to the monitoring ADR. The deployment and monitoring research covers this.
- A16 DNS and certificates: hosted zone and certificate resources are small, but they need a domain the team owns. So the starter writes `dns.tf` with resources commented out and a TODO, behind `var.domain_name = ""`.

## Not verified

- The GCP backup pairs for US and EU, and the Azure pairs for US and EU (only India was read today).
- Whether Cloud SQL's **default** backup location for an `asia-south1` instance is a multi-region outside India. If so, an explicit `backup_configuration.location = "asia-south1"` (or the second Indian region) is needed for residency. The starter should set it explicitly either way.
- That Azure Container Apps is available in Central India (not read today).
- `versions.tf` of the GCP and Azure modules, `apigateway-v2` and `iam`. The minimum Terraform versions for these were not read.
- Exact prices: NAT gateway, EKS control plane, cross-region snapshot copy. Any cost line in an estimate must come from the pricing research, not from this note.
- That every pinned module version passes `terraform validate` together with aws provider `~> 6.75`. A test in Buildstrata's own CI should run `terraform init -backend=false && terraform validate` on each generated starter. That test is part of the recommendation.
- checkov-action's real release cadence (its GitHub "latest release" is from 2022).

## Recommendation

Generate a Terraform/OpenTofu starter when F1 is Terraform or OpenTofu and F2 is AWS, GCP or Azure. Use layout A1: one root module, one `.tfvars` and one `.tfbackend` file per environment, plus a `bootstrap/` root for the state bucket and the CI roles. Generate it into the infra repo root when B2 gives a separate infra repo, and into `infra/` beside `apps/` in a single-repo monorepo. AWS gets a real starter for each F3 option except App Runner, which falls back to Fargate (Finding 3). GCP gets Cloud Run + Cloud SQL, and Azure gets Container Apps + PostgreSQL Flexible Server. Both are lighter, with more TODOs. For F2 = Vercel / Netlify, DigitalOcean or On-prem, or F1 = Pulumi, CDK, Bicep or Manual, write nothing except a README TODO. Each needs its own research.

The deciding needs: the same code runs in every environment (A1 over A2); separate state and roles for prod (A1 over A3); no long-lived keys (OIDC); and the backup copy stays in the F9 country (the region map). Runner-up: A2 (folder per environment). It is easy to read but drifts.

### Pinned versions (house defaults, refreshed by a maintainer script like `scripts/pin-base-images.py`)

```
terraform            1.17.3     (required_version = ">= 1.11.1, < 2.0.0": RDS module needs 1.11.1)
opentofu             1.13.13
tflint               0.66.0     rulesets: terraform 0.17.0, aws 0.50.0, google 0.41.0, azurerm 0.33.0
trivy (config scan)  0.77.0     via aquasecurity/trivy-action v0.36.0
providers            aws ~> 6.75 | google ~> 8.12 | azurerm ~> 5.16 | random ~> 3.9
modules (exact)      vpc 6.9.0, rds 7.2.2, ecs 7.9.0, alb 10.5.1, ecr 3.2.1, ec2-instance 6.4.1,
                     eks 21.31.0, lambda 8.13.4, apigateway-v2 6.1.1, s3-bucket 5.18.0, iam 6.12.0,
                     cloud-run (v2) 0.36.0, sql-db 28.4.0, network 18.4.0,
                     avm containerapp 0.10.0, avm postgresql flexible 0.3.0, avm vnet 0.23.0
actions              SHAs in Finding 6
```

`.terraform.lock.hcl` is committed. `make lock` runs `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64`, so CI and Macs share one lock file. `.tool-versions` (I11, mise) gets the `terraform` or `opentofu` line and `tflint`.

### Files (`<root>` = infra repo root, or `infra/` in a monorepo)

| File | Key content |
|---|---|
| `<root>/versions.tf` | `required_version`, `required_providers` (pins above), and `backend "s3" {}` (or `gcs` / `azurerm`) left empty for partial configuration |
| `<root>/providers.tf` | `provider "aws" { region = var.region; default_tags { tags = { project, environment, managed_by = "terraform" } } }`, plus `provider "aws" { alias = "backup"; region = var.backup_region }` when K4 is the second option |
| `<root>/variables.tf` | `project`, `environment` (validated against the F4 list), `region`, `backup_region`, `db_engine` (`postgres` / `mysql` from D-section), `db_instance_class`, `backup_retention_days`, `log_retention_days`, `monthly_budget_usd`, `budget_alert_emails`, `domain_name` |
| `<root>/main.tf` | `module "network"` (vpc 6.9.0: 2 AZs, public, private and database subnets; `single_nat_gateway = true` outside prod, none for the EC2 option), `module "app"` (the F3 file below), `module "db"` |
| `<root>/compute-<f3>.tf` (one file, chosen by F3) | **ecs-fargate**: ecr + alb + ecs cluster and service (1 task, the image from ECR, port from the stack pack, the health check path from K3 `/health/`), with secrets injected from Secrets Manager. **ec2-caddy** (F3 default): ec2-instance (t4g.small, Amazon Linux 2023, IMDSv2 required, SSM Session Manager instead of SSH, no key pair), Elastic IP, a security group for 80/443 only, `user_data` from `templates/ec2-user-data.sh.tftpl` (install Docker, log in to ECR, run the app and Caddy with automatic HTTPS), and an IAM role to pull from ECR and read its secrets. **eks**: eks 21.31.0 with one managed node group and a TODO for ingress, add-ons and the app deployment (stated plainly as a skeleton). **lambda**: lambda 8.13.4 (image or zip from the stack pack) + apigateway-v2 HTTP API, Lambda in the private subnets, and a TODO for RDS Proxy. **PaaS on AWS**: the ecs-fargate file, with a comment that cites Finding 3 |
| `<root>/database.tf` | rds 7.2.2: engine from D-section, `manage_master_user_password = true`, `storage_encrypted = true`, `deletion_protection = var.environment == "prod"`, `skip_final_snapshot = false` in prod, `backup_retention_period` = 7 (K4 option 1) or 30 (K4 option 2), private database subnets, security group from the app only. K4 option 2 adds the `db_instance_automated_backups_replication` submodule with `providers = { aws = aws.backup }`, prod only |
| `<root>/secrets.tf` | One `aws_secretsmanager_secret` per name in the stack pack's `.env.example` secret list (D17), with no value, and the IAM policy for the app to read them |
| `<root>/logging.tf` | `aws_cloudwatch_log_group` per service with `retention_in_days = var.log_retention_days` (30 from F14). Other F14 answers: no resource, a TODO |
| `<root>/budget.tf` | Only when F15 is the first option: `aws_budgets_budget` monthly COST with notifications at 80 and 100 % to `var.budget_alert_emails` |
| `<root>/dns.tf` | Route 53 zone and ACM certificate, commented out, with a TODO naming A16 |
| `<root>/outputs.tf` | App URL, ECR repository URL, DB endpoint, the ARN of the DB secret (never its value) |
| `<root>/env/<env>.tfvars` (one per F4 environment) | `environment`, sizes (smaller outside prod), `backup_retention_days`, `monthly_budget_usd` (the prod value from the estimate, TODO if missing) |
| `<root>/env/<env>.s3.tfbackend` | `bucket = "<project>-tfstate-<account-suffix>"`, `key = "<env>/terraform.tfstate"`, `region = "<F9 primary>"`, `use_lockfile = true`, `encrypt = true` (gcs: `bucket`, `prefix = "<env>"`; azurerm: `storage_account_name`, `container_name = "tfstate"`, `key = "<env>.tfstate"`, `use_azuread_auth = true`) |
| `<root>/bootstrap/main.tf` | Local state. s3-bucket 5.18.0 for state (versioning on, SSE, public access blocked, `attach_deny_insecure_transport_policy = true`), GitHub OIDC provider, role `<project>-tf-plan` (ReadOnlyAccess plus state bucket read and write, trusted for `repo:<org>/<repo>:pull_request`) and role `<project>-tf-apply-<env>` (trusted only for `repo:<org>/<repo>:environment:<env>`). The policy for the apply role is a TODO (AdministratorAccess with a loud comment to narrow it) |
| `<root>/bootstrap/README.md` | The one-time steps: `make bootstrap`, then `make bootstrap-migrate` |
| `<root>/.tflint.hcl` | `plugin "terraform" { enabled = true, preset = "recommended" }`, plus `plugin "aws" { enabled = true, version = "0.50.0", source = "github.com/terraform-linters/tflint-ruleset-aws" }` (google or azurerm for the other clouds) |
| `<root>/.trivyignore` | Empty, with a comment: every ignore needs a reason and a date |
| `<root>/.gitignore` | `.terraform/`, `*.tfstate`, `*.tfstate.*`, `*.tfplan`, `crash.log`, `override.tf*`, but **not** `.terraform.lock.hcl` |
| `<root>/README.md` | What gets created, the bootstrap steps, the `make` targets, the region and backup choices with the F9 and K4 ids, the Terraform BSL line and the OpenTofu option, and the TODO list |
| `.github/workflows/infra.yml` | See below |
| `docs/runbooks/restore.md` | Already promised by K4's `drives`. The restore steps for the generated RDS setup: PITR, restore from the second-region copy |

### CI (`.github/workflows/infra.yml`, F1 Terraform shown; OpenTofu swaps the setup action and the binary)

- Trigger: `pull_request` and `push` to `main` on `paths: [<root>/**]`, and `push` of tags `v*`.
- Job `check` (every PR): `terraform fmt -check -recursive`, `terraform init -backend=false`, `terraform validate`, `tflint --init` then `tflint --recursive`, and a trivy-action config scan (`scan-type: config`, `severity: HIGH,CRITICAL`, `exit-code: 1`). Needs no cloud credentials.
- Job `plan` (PR, one per environment in a matrix): `permissions: { id-token: write, contents: read, pull-requests: write }`, configure-aws-credentials with the `tf-plan` role, `make plan ENV=<env>`. The plan summary goes in the job summary, and the plan file is not uploaded (it can hold secrets).
- Job `apply`: push to `main` applies `dev` and then `staging` (when F4 has it). A `v*` tag applies `prod`. Each apply job uses `environment: <env>` so GitHub environment protection (required reviewers on prod) gates it, and assumes the `tf-apply-<env>` role. `concurrency: infra-<env>` stops two applies racing. This matches review item 14 (merge to main deploys staging, a tag deploys prod).

### Makefile targets (shown for S3; `TF ?= terraform`, set to `tofu` when F1 = OpenTofu)

```make
ENV ?= dev
TF  ?= terraform
TF_DIR ?= infra            # "." in a separate infra repo
BACKEND = env/$(ENV).s3.tfbackend
VARS    = env/$(ENV).tfvars

tf-init:     ; cd $(TF_DIR) && $(TF) init -reconfigure -backend-config=$(BACKEND)
tf-plan:     tf-init ; cd $(TF_DIR) && $(TF) plan -var-file=$(VARS) -out=$(ENV).tfplan
tf-apply:    ; cd $(TF_DIR) && $(TF) apply $(ENV).tfplan          # applies the reviewed plan only
tf-destroy:  tf-init ; @[ "$(ENV)" != "prod" ] || (echo "refusing to destroy prod" && exit 1); cd $(TF_DIR) && $(TF) destroy -var-file=$(VARS)
tf-fmt:      ; cd $(TF_DIR) && $(TF) fmt -recursive
tf-validate: ; cd $(TF_DIR) && $(TF) init -backend=false -input=false && $(TF) validate
tf-lint:     ; cd $(TF_DIR) && tflint --init && tflint --recursive
tf-scan:     ; trivy config --severity HIGH,CRITICAL --exit-code 1 $(TF_DIR)
tf-lock:     ; cd $(TF_DIR) && $(TF) providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64
tf-check:    tf-fmt tf-validate tf-lint tf-scan
bootstrap:   ; cd $(TF_DIR)/bootstrap && $(TF) init && $(TF) apply
bootstrap-migrate: ; cd $(TF_DIR)/bootstrap && $(TF) init -migrate-state -backend-config=../env/bootstrap.s3.tfbackend
```

In a separate infra repo the targets drop the `tf-` prefix (`make plan ENV=staging`). In a monorepo the prefix keeps them apart from the app's `make test` and `make migrate`. `make check` (the repo-wide target) calls `tf-check`. `lefthook.yml` runs `terraform fmt -check` on staged `*.tf` files.

### Buildstrata-side changes this implies (for the ADR)

1. A `stack-packs/terraform-<cloud>/` input (or `templates/holds/infra/`) with the files above as `.tmpl`, chosen by F2 and F3, and new pins in `defaults/house-defaults.yaml` (versions and region map), refreshed by a `scripts/pin-terraform.py --check`.
2. The generator writes into the infra repo root or into `infra/`, depending on B2.
3. A Buildstrata CI test that renders each F2 × F3 starter and runs `terraform init -backend=false && terraform validate && tflint` on it (no cloud credentials needed).
4. Change F4's `drives` from "Terraform workspaces" to "One tfvars and backend file per environment, CI stages".
5. Raise separately with the developer: F3's option text "PaaS (App Runner / App Service)" is out of date for AWS (Finding 3).
6. Review item 23: the second region for F9 = India is ap-south-2 / asia-south2 / South India, and the copy's storage and transfer cost must be added to the estimate.

## Addendum, 2026-12-29: versions and processor type (trial #123)

| Fact | Source, seen 2026-12-29 |
|---|---|
| RDS for PostgreSQL supports major version 18 from 18.1; later minor versions up to 18.7 are listed | [What's new, 2025-11](https://aws.amazon.com/about-aws/whats-new/2025/11/amazon-rds-postgresql-major-version-18/), [RDS for PostgreSQL release notes](https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-versions.html) |
| Cloud SQL for PostgreSQL 18 is generally available (2025-12-16) | [Cloud SQL for PostgreSQL release notes](https://cloud.google.com/sql/docs/postgres/release-notes) |
| Azure Database for PostgreSQL flexible server 18 is generally available (release notes, November 2025) | [Microsoft Tech Community, PostgreSQL 18 GA](https://techcommunity.microsoft.com/blog/adforpostgresql/postgresql-18-now-ga-on-azure-postgres-flexible-server/4469802) |
| GitHub-hosted `ubuntu-24.04-arm` runners work in private repositories (2 vCPUs), and in public ones (4 vCPUs) | [GitHub changelog, 2026-01-29](https://github.blog/changelog/2026-01-29-arm64-standard-runners-are-now-available-in-private-repositories), [Supported runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) |

So the starter's PostgreSQL is 18, as local development and CI already run (#142), and the AWS deploy builds its images on an arm64 runner for the Graviton servers, natively, without QEMU (#135). Not checked: whether RDS for MySQL offers 8.4 (local runs `mysql:8.4`, the starter 8.0); that version stays for a maintainer to decide.
