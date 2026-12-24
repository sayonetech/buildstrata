# Security policy

Buildstrata generates hooks, settings and CI files that run on developers' machines and in their pipelines, so we take security reports seriously.

## Reporting a vulnerability

Please **do not open a public issue**. Use one of these:

1. GitHub private vulnerability reporting: [Report a vulnerability](https://github.com/sayonetech/buildstrata/security/advisories/new) (preferred).
2. Email **renjith@sayonetech.com** with "SECURITY" in the subject.

Include the affected skill, template or file, the version, how to reproduce, and the impact you see.

## What to expect

- Acknowledgement within 5 working days.
- An assessment and a planned fix date within 15 working days.
- We agree a disclosure date with you and credit you in the advisory unless you prefer otherwise.

## Scope

In scope: this repository's skills, hooks, templates, generated files and the `buildstrata:install` machine setup. Third-party plugins and skills the installer fetches belong to their own projects; report to them (and tell us if we should unpin or drop one).

## Supported versions

Until 1.0, only the latest release receives fixes.
