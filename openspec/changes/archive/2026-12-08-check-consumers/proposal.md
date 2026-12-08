# Proposal

## Why

The shared policy asks consumers to set a three-day release age in every package manager that lock file maintenance refreshes, and nothing checked it. On 2026-12-08, ancient-kingdoms-mods had never set it for pnpm, so its lock file held packages younger than a day, and its uv lock still has no gate. The same day, Renovate bumped bloodline-compendium's `global.json` SDK alone while `flake.nix` downloads a pinned SDK, ancient-kingdoms-mods' pnpm 12 update could not run under the dev shell's pnpm 10, and a weekly Nix update split nix-config's OpenSpec version from its Windows pin and CI workflow. Each failure surfaced only after the update stalled.

## What Changes

- Add a consumer check that reads a repository's tracked files and reports a lock file without a release-age gate while maintenance stays on, a `.NET` SDK coupled to a Nix pin, pnpm settings that a pinned pnpm 11 or newer no longer reads, a pnpm dev shell that cannot switch to the pinned pnpm, and an OpenSpec pin that differs from the CLI of the workflow the repository calls.
- Publish it as a reusable workflow that consumers call from CI.

## Capabilities

### New Capabilities

- `consumer-policy-check`: the reusable check and what it reports.

## Impact

Consumers add one CI job. Until a consumer's findings are fixed, that job fails.
