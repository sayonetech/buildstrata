# production: the values that differ between environments. `make plan ENV=production` reads this file.
environment = "production"
# The database size.
db_instance_class = "db.t4g.small"
# Days of backups (K4).
backup_retention_days = 7
# TODO: the monthly amount from the estimate (docs/estimation/), and who gets the alerts.
monthly_budget_usd  = 100
budget_alert_emails = []
# The image tag CI deploys (a git SHA). Empty until the first image is pushed: nothing runs yet.
app_image_tag = ""
