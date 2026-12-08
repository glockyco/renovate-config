# Proposal

## Why

On 2026-12-08, bloodline-compendium's pin updates labelled System.CommandLine 3 and Microsoft.Bcl.Memory 11 as routine. A bare NuGet version is a minimum, so a pin selects the newest release, here a new major, and the routine policy would have merged it without review. Any open range such as `>=1.0` behaves the same way.

## What Changes

- Treat a pin as routine only when it keeps the major version of the current value.

## Capabilities

### Modified Capabilities

- `shared-renovate-policy`: pins that reach a new major wait for review without the `routine` label.

## Impact

Pins within a major still merge themselves. Pins that would reach a new major lose automerge and the label.
