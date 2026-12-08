# Design

## Decisions

Check each consumer in its own CI through a reusable workflow, as consumers already do for OpenSpec. A central audit would need a credential that reads every repository, including private ones, and would report drift only after it merged. In the consumer's CI the check fails on the pull request that causes the drift, including Renovate's own.

Read tracked files with Python's standard library, so the workflow installs nothing. The check models the Renovate settings that turn lock file maintenance off: the global switch, the manager switch, `enabledManagers`, the default-off Nix manager and package rules that match by manager, update type, file name or dependency name. A rule with any other matcher may apply more narrowly than the check can tell, so it does not count as turning maintenance off.

Fetch the OpenSpec CLI version from omp-agent-setup's `package.json` at the referenced commit, because that file selects the workflow's CLI.

## Risks

A coupling the check does not model, such as a Node version in CI and in a dev shell, still needs a local rule and review.
