# Proposal

## Why

Routine updates are meant to merge themselves, so a routine update that fails its checks has stalled, while a failing major waits for a deliberate upgrade. Tools that watch the repositories, such as Workbench, cannot tell the two apart from a pull request alone. Digest and pin updates also merge nowhere today, so they pile up without failing anything.

## What Changes

- Define routine updates once: minor, patch, digest, pin, pin digest and lock file maintenance updates.
- Automerge routine updates and label their pull requests `routine`. Majors stay unlabelled and wait for review.
- Keep the label when a consumer turns automerge off, because the label names the kind of update, not whether it merges.

## Goals and Non-Goals

- The label is part of the shared routine policy, the one label the preset defines. Project labels stay with consumers.
- Grouping is unchanged: only minor and patch updates join `non-major dependencies`.

## Capabilities

### Modified Capabilities

- `shared-renovate-policy`: Routine updates include digest and pin updates and carry the `routine` label.

## Impact

- Every consumer's digest and pin updates start to merge themselves. nix-config extends its review-only rule to them.
- Open routine pull requests gain the label on Renovate's next run.
