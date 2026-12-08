# Proposal

## Why

On 2026-12-08, four repositories had a routine update stalled by a formatter release. prettier-plugin-svelte 4.2 and CSharpier 1.4 reformat files nobody changed, so the update failed the format check until someone formatted the repository. In ancient-kingdoms-mods, that one plugin held back 28 unrelated updates in the shared routine group, and in ardenfall-compendium it arrived through lock file maintenance, which no group can isolate. Mend's hosted Renovate cannot run a formatter after an update.

## What Changes

- Group formatter packages as `formatters` and pin them, so lock file maintenance cannot move them and their updates stall alone, naming the cause.

## Capabilities

### Modified Capabilities

- `shared-renovate-policy`: formatter updates are pinned and grouped apart from other routine updates.

## Impact

Each consumer gets one routine pin pull request for its formatters, then formatter updates in a separate `formatters` pull request. Consumer groups, such as obsidian-workbench's `biome`, still take precedence.
