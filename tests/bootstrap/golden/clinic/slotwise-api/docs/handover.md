# Handover: SlotWise

What the receiving team needs to own and run this product. Fill the gaps before handover.

## Ownership

- Project type: Client project (client owns the code)
- Accounts (git, cloud, app stores, third-party keys): Ours during the build, moved to the client at handover
- Domains, DNS and SSL certificates: Us during the build, moved to the client at handover
- Support after delivery: 60 days

## Checklist

- [ ] Code: every repo transferred or shared with the owner, branch protection kept
- [ ] Cloud account: owner is the account root, our access removed or scoped
- [ ] App store accounts (if any): owner holds the developer account, signing keys handed over safely
- [ ] Domains, DNS and SSL: registrar and DNS hosting transferred, certificate renewal explained
- [ ] Secrets: rotated at handover, none left in repos or chat
- [ ] Third-party services: each account, plan and billing owner listed
- [ ] Runbooks, ADRs and `docs/system/` walked through with the owner
- [ ] Backups: restore tested in front of the owner

## Where things are

<!-- buildstrata:prose handover: A table of what lives where (repos, cloud accounts, domains, dashboards, CI, secrets manager), from docs/adr and the infrastructure repo. Names and places only, never keys. -->
<!-- /buildstrata:prose -->
