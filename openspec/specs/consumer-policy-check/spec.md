# consumer-policy-check Specification

## Purpose

Lets each consumer verify in CI the parts of the shared policy that Renovate cannot enforce: package manager release-age gates for lock file maintenance, and versions that must change together across files.

## Requirements

### Requirement: Consumers check what Renovate cannot

The repository MUST publish a reusable workflow that checks a consumer's tracked files and fails with one line per finding. It MUST report a lock file whose package manager has no release-age gate of at least three days while lock file maintenance stays on for that manager. Lock files without their manifest and managers that Renovate leaves off MUST NOT be reported.

#### Scenario: A pnpm project without a release age

- **WHEN** a consumer has `pnpm-lock.yaml` and no `minimumReleaseAge` of at least 4320 minutes
- **THEN** the check fails and names the setting

#### Scenario: A manager without an age gate

- **WHEN** a consumer has a NuGet `packages.lock.json` beside its project and no rule that turns off NuGet lock file maintenance
- **THEN** the check fails and asks for that rule

#### Scenario: A narrower rule

- **WHEN** the only rule turning maintenance off also matches by a matcher the check does not model
- **THEN** the check still reports the lock file

### Requirement: The .NET SDK moves with its Nix pin

The check MUST report a `global.json` SDK that differs from an SDK version a `.nix` file pins, and Renovate updates of that SDK unless the consumer disables them.

#### Scenario: Renovate bumps the SDK alone

- **WHEN** `global.json` selects SDK 10.0.404 and `flake.nix` pins 10.0.403
- **THEN** the check fails and names both versions

### Requirement: pnpm settings match the pinned pnpm

When `package.json` pins pnpm 11 or newer, the check MUST report build settings that pnpm 11 removed and `.npmrc` settings other than authentication and registry. When it pins pnpm 12 or newer, the check MUST report a dev shell pnpm older than 11.

#### Scenario: A project moves to pnpm 12

- **WHEN** `package.json` pins pnpm 12, `pnpm-workspace.yaml` still lists `onlyBuiltDependencies`, `.npmrc` sets `engine-strict` and the dev shell installs pnpm 10
- **THEN** the check reports all three

### Requirement: OpenSpec pins match the shared workflow

The check MUST report an OpenSpec version pinned in a hook message or an npm manifest that differs from the CLI that the referenced omp-agent-setup workflow installs, and Renovate updates of that workflow reference unless the consumer disables them.

#### Scenario: A hook pins an older OpenSpec

- **WHEN** a hook expects OpenSpec 2.2.0 and the CI workflow reference installs 2.3.0
- **THEN** the check fails and names both versions
