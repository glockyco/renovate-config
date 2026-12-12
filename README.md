# renovate-config

Shared Renovate dependency update policy for glockyco repositories. Use it in a repository where Renovate is enabled to inherit the common update policy without copying it.

## Use the preset

Add the preset to the repository's Renovate configuration:

```json
{
  "extends": ["local>glockyco/renovate-config"]
}
```

Renovate resolves this preset to [default.json](default.json), the source for scheduling, grouping, lock file maintenance and pull request limits. The shared rules collect routine updates and preserve upstream release families. Add repository-specific package rules in your own configuration to override shared groups where your project needs a different review boundary.

Formatters (Prettier and its plugins, Biome, dprint, CSharpier, Ruff, Black and isort) are pinned and update in their own `formatters` pull request, because a new release can reformat files nobody changed. When that pull request fails its format check, run the repository's formatter on its branch and push the result. Lock file maintenance cannot move a pinned formatter, so the routine pull requests keep merging meanwhile.

The preset does not install or enable Renovate. Once Renovate is enabled, it uses the inherited policy to open dependency update pull requests. Changes to this shared preset affect every repository that references it.

## Release age and automerge

Renovate proposes a release only once it is three days old. Routine updates, which are minor, patch, digest, pin and lock file maintenance updates, then merge themselves once the repository's checks pass, and majors wait for review. A pin counts as routine only while it keeps the major version of the current value: a bare NuGet version or an open range such as `>=1.0` allows newer majors, and a pin to one of them waits for review. A repository that must review every update, for example because a change needs acceptance on a workstation, sets `"automerge": false` in a local package rule.

Where branch protection requires the checks, turn on "Allow auto-merge" in the repository's settings, so GitHub merges as soon as they pass. A repository without required checks, such as a private repository on GitHub's free plan, gives GitHub nothing to wait for, so GitHub refuses to enable auto-merge on its pull requests and the setting has no effect. Renovate then merges routine updates itself on a later run once their checks pass.

Routine pull requests carry the `routine` label, also where a repository turns automerge off. A routine update that keeps failing its checks has stalled, while a major waits for a deliberate upgrade. Workbench relies on the label to tell them apart.

Renovate skips .NET SDK 11 because it adds no support time over .NET 10 LTS. .NET 10 patches and .NET 12 LTS remain eligible. The hold does not apply to NuGet libraries.

Configure the same three-day gate in each package manager used for lock file maintenance, because Renovate cannot age what a lockfile refresh resolves. The preset clears Renovate's age setting only for lock file maintenance. See [Renovate's release-age guidance](https://docs.renovatebot.com/key-concepts/minimum-release-age/).

If a manager cannot enforce the repository's release-age policy, disable lock file maintenance for that manager in a local package rule and explain why in its description:

```json
{
  "packageRules": [
    {
      "description": "This manager has no release-age gate, so lock file maintenance cannot enforce the repository's release-age policy.",
      "matchManagers": ["composer"],
      "matchUpdateTypes": ["lockFileMaintenance"],
      "enabled": false
    }
  ]
}
```

Replace the example manager with the affected manager. Keep supported managers enabled so their package-manager age gates can govern maintenance.

## Check a repository

Renovate cannot see whether a package manager holds back new releases, or whether a version it updates in one file must match another file. Call the [consumer workflow](.github/workflows/consumer.yml) from your CI at the full commit SHA of a release tag, so a pull request that breaks either fails:

```yaml
jobs:
  renovate-policy:
    uses: glockyco/renovate-config/.github/workflows/consumer.yml@<full commit SHA> # vX.Y.Z
```

It reports:

- a lock file whose package manager enforces no three-day release age while lock file maintenance stays on for it,
- a `global.json` SDK that differs from the SDK a `.nix` file pins, or that Renovate may update without it,
- for a project that pins pnpm 11 or newer, build settings pnpm 11 removed and `.npmrc` settings other than authentication and registry, and for pnpm 12 or newer a dev shell pnpm older than 11, which cannot switch to it,
- an OpenSpec pin in a hook or npm manifest that differs from the CLI of the omp-agent-setup workflow the repository calls, or a workflow reference Renovate may update without the pin.

Run it locally from the repository root with `python3 path/to/renovate-config/scripts/check_consumer.py`. It reads tracked files only.

## Development

Edit [default.json](default.json) to change the shared policy. [CI](.github/workflows/ci.yml) validates the preset with Renovate's own validator, tests the [consumer check](scripts/check_consumer.py) and checks the repository's [accepted policy](openspec/specs/shared-renovate-policy/spec.md) and [OpenSpec changes](openspec/changes). With Nix on a platform supported by [flake.nix](flake.nix), run all checks locally with:

```sh
nix flake check
```

Consumers pin the consumer workflow by commit and Renovate proposes newer release tags to them. After merging a change to the [consumer check](scripts/check_consumer.py) or its [workflow](.github/workflows/consumer.yml), tag the merged commit with the next `vX.Y.Z`. Consumers pick up a preset change on Renovate's next run without a tag.
