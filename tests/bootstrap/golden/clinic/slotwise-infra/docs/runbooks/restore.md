# Restore the database

K4: Daily backups, 7-day point-in-time restore, restore test each quarter (lose at most 24 h, back in 4 h). This runbook restores the database ./database.tf creates. Rehearse it each quarter on staging and write down how long it took.

## Point-in-time restore (same region)

RDS keeps 7 days of automated backups and can restore to any second in them, into a NEW instance:

1. Pick the time just before the damage (UTC).
2. `aws rds restore-db-instance-to-point-in-time --source-db-instance-identifier slotwise-<env> --target-db-instance-identifier slotwise-<env>-restored --restore-time <time> --db-subnet-group-name <the database subnet group> --vpc-security-group-ids <the db security group>`
3. Check the data in the new instance (Session Manager on the server, or a one-off task).
4. Point the app at it: rename the old instance away and the new one to `slotwise-<env>`, then `terraform import` or move the state so Terraform manages the restored instance. TODO: write down the exact state commands after the first rehearsal.
