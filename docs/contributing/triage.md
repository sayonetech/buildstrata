# Triage

New issues arrive with `needs-triage` and a type label from their form: `bug`, `enhancement`, `install-set`, `stack-pack` or `documentation`.

1. **Complete?** Required fields filled, including who filed it and a human-written summary. If not, ask once and add `needs-info`; close after 14 days without a reply.
2. **Ours?** If the problem is in a third-party skill or plugin we install, point to its upstream tracker and label `upstream`.
3. **Duplicate?** Link the original, label `duplicate`, close.
4. **Accepted:** remove `needs-triage`; add `good first issue` or `help wanted` when it is well scoped.

Pull requests: check the template is filled (who submitted, human summary, evidence), one concern per PR, DCO and CI green. Agent-written PRs without evidence of a person reviewing the diff are closed with a pointer to the template.
