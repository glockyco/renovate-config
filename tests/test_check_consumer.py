import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_consumer import check, duration_seconds  # noqa: E402

PRESET = {"extends": ["local>glockyco/renovate-config"]}
SHA = "18cd7ba16f9514b649004d4e0c3fd9282765050f"


class Repository:
    def __init__(self, files: dict[str, str]) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)

    def check(self, cli: str = "2.3.0") -> list[str]:
        return check(self.root, cli_for=lambda sha: cli)

    def close(self) -> None:
        self.directory.cleanup()


def renovate(**config) -> str:
    return json.dumps({**PRESET, **config})


class CheckTest(unittest.TestCase):
    def findings(self, files: dict[str, str], cli: str = "2.3.0") -> list[str]:
        repository = Repository(files)
        try:
            return repository.check(cli)
        finally:
            repository.close()

    def test_requires_the_shared_preset(self):
        self.assertEqual(
            self.findings({"renovate.json": json.dumps({"extends": ["config:recommended"]})}),
            ["renovate.json: extend local>glockyco/renovate-config."],
        )

    def test_pnpm_without_release_age_is_reported(self):
        findings = self.findings({"renovate.json": renovate(), "package.json": "{}", "pnpm-lock.yaml": ""})
        self.assertEqual(len(findings), 1)
        self.assertIn("minimumReleaseAge in pnpm-workspace.yaml", findings[0])

    def test_pnpm_with_three_days_passes(self):
        self.assertEqual(
            self.findings({
                "renovate.json": renovate(),
                "package.json": "{}",
                "pnpm-lock.yaml": "",
                "pnpm-workspace.yaml": "packages:\n  - site\n\nminimumReleaseAge: 4320\n",
            }),
            [],
        )

    def test_pnpm_with_one_day_is_reported(self):
        findings = self.findings({
            "renovate.json": renovate(),
            "package.json": "{}",
            "pnpm-lock.yaml": "",
            "pnpm-workspace.yaml": "minimumReleaseAge: 1440\n",
        })
        self.assertEqual(len(findings), 1)

    def test_bun_reads_the_install_table(self):
        files = {"renovate.json": renovate(), "package.json": "{}", "bun.lock": ""}
        self.assertEqual(len(self.findings({**files, "bunfig.toml": "minimumReleaseAge = 259200\n"})), 1)
        self.assertEqual(self.findings({**files, "bunfig.toml": "[install]\nminimumReleaseAge = 259200\n"}), [])

    def test_npm_reads_npmrc_beside_the_lock(self):
        self.assertEqual(
            self.findings({
                "renovate.json": renovate(),
                "tools/package.json": "{}",
                "tools/package-lock.json": "{}",
                "tools/.npmrc": "min-release-age=3\n",
            }),
            [],
        )

    def test_uv_needs_a_relative_exclude_newer(self):
        files = {"renovate.json": renovate(), "uv.lock": ""}
        self.assertEqual(len(self.findings({**files, "pyproject.toml": "[project]\nname = 'x'\n"})), 1)
        self.assertEqual(
            len(self.findings({**files, "pyproject.toml": "[tool.uv]\nexclude-newer = '2026-01-01T00:00:00Z'\n"})), 1
        )
        self.assertEqual(self.findings({**files, "pyproject.toml": "[tool.uv]\nexclude-newer = '3 days'\n"}), [])

    def test_a_lock_without_its_manifest_is_ignored(self):
        self.assertEqual(self.findings({"renovate.json": renovate(), "nix/openspec/package-lock.json": "{}"}), [])

    def test_nuget_needs_maintenance_disabled(self):
        files = {"src/App/App.csproj": "<Project/>", "src/App/packages.lock.json": "{}"}
        findings = self.findings({**files, "renovate.json": renovate()})
        self.assertEqual(len(findings), 1)
        self.assertIn("cannot hold back new releases", findings[0])
        rule = {"matchManagers": ["nuget"], "matchUpdateTypes": ["lockFileMaintenance"], "enabled": False}
        self.assertEqual(self.findings({**files, "renovate.json": renovate(packageRules=[rule])}), [])

    def test_a_narrower_rule_does_not_count(self):
        rule = {"matchManagers": ["nuget"], "matchDepTypes": ["devDependencies"], "enabled": False}
        files = {"App.csproj": "<Project/>", "packages.lock.json": "{}", "renovate.json": renovate(packageRules=[rule])}
        self.assertEqual(len(self.findings(files)), 1)

    def test_global_maintenance_off_passes(self):
        files = {"App.csproj": "<Project/>", "packages.lock.json": "{}"}
        self.assertEqual(self.findings({**files, "renovate.json": renovate(lockFileMaintenance={"enabled": False})}), [])

    def test_nix_is_off_unless_enabled(self):
        files = {"flake.nix": "{}", "flake.lock": "{}"}
        self.assertEqual(self.findings({**files, "renovate.json": renovate()}), [])
        self.assertEqual(len(self.findings({**files, "renovate.json": renovate(nix={"enabled": True})})), 1)

    def test_dotnet_sdk_coupled_to_the_flake_must_not_update_alone(self):
        files = {
            "global.json": json.dumps({"sdk": {"version": "10.0.403"}}),
            "flake.nix": 'sdkVersion = "10.0.403";',
        }
        findings = self.findings({**files, "renovate.json": renovate()})
        self.assertEqual(len(findings), 1)
        self.assertIn("Renovate updates the .NET SDK here alone", findings[0])
        rule = {"matchDepNames": ["dotnet-sdk"], "enabled": False}
        self.assertEqual(self.findings({**files, "renovate.json": renovate(packageRules=[rule])}), [])

    def test_dotnet_sdk_bumped_without_the_flake_is_reported(self):
        rule = {"matchDepNames": ["dotnet-sdk"], "enabled": False}
        files = {
            "global.json": json.dumps({"sdk": {"version": "10.0.404"}}),
            "flake.nix": 'sdkVersion = "10.0.403";',
            "renovate.json": renovate(packageRules=[rule]),
        }
        self.assertEqual(
            self.findings(files),
            ["global.json: selects .NET SDK 10.0.404, but flake.nix installs 10.0.403. Change both together."],
        )

    def test_dotnet_sdk_from_nixpkgs_may_update(self):
        files = {
            "global.json": json.dumps({"sdk": {"version": "10.0.403"}}),
            "flake.nix": "pkgs.dotnetCorePackages.sdk_10_0",
            "renovate.json": renovate(),
        }
        self.assertEqual(self.findings(files), [])

    def test_pnpm_ten_cannot_switch_to_twelve(self):
        files = {
            "renovate.json": renovate(),
            "package.json": json.dumps({"packageManager": "pnpm@12.26.0"}),
            "flake.nix": "packages = [ pkgs.pnpm_10 ];",
        }
        findings = self.findings(files)
        self.assertEqual(len(findings), 1)
        self.assertIn("pnpm 10 cannot switch to the pnpm 12", findings[0])
        files["flake.nix"] = "packages = [ pkgs.pnpm_11 ];"
        self.assertEqual(self.findings(files), [])

    def test_pnpm_eleven_needs_allow_builds_and_workspace_settings(self):
        files = {
            "renovate.json": renovate(),
            "package.json": json.dumps({"packageManager": "pnpm@12.26.0"}),
            "pnpm-workspace.yaml": "onlyBuiltDependencies:\n  - esbuild\nminimumReleaseAge: 4320\n",
            ".npmrc": "engine-strict=true\n//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n",
        }
        findings = self.findings(files)
        self.assertEqual(len(findings), 2)
        self.assertIn("no longer reads onlyBuiltDependencies", findings[0])
        self.assertIn("ignores engine-strict", findings[1])
        files["pnpm-workspace.yaml"] = "allowBuilds:\n  esbuild: true\nminimumReleaseAge: 4320\nengineStrict: true\n"
        files[".npmrc"] = "//registry.npmjs.org/:_authToken=${NPM_TOKEN}\n"
        self.assertEqual(self.findings(files), [])

    def test_pnpm_ten_keeps_its_settings(self):
        files = {
            "renovate.json": renovate(),
            "package.json": json.dumps({"packageManager": "pnpm@10.34.5"}),
            "pnpm-workspace.yaml": "onlyBuiltDependencies:\n  - lefthook\n",
            ".npmrc": "engine-strict=true\n",
        }
        self.assertEqual(self.findings(files), [])

    def openspec_files(self, hook: str, rules: list) -> dict[str, str]:
        return {
            "renovate.json": renovate(packageRules=rules),
            "scripts/validate-openspec.sh": f'echo "Expected OpenSpec {hook}, observed $version."',
            ".github/workflows/ci.yml": f"uses: glockyco/omp-agent-setup/.github/workflows/openspec.yml@{SHA} # v0.25.0",
        }

    def test_openspec_hook_must_match_the_workflow_cli(self):
        rule = {"matchManagers": ["github-actions"], "matchPackageNames": ["glockyco/omp-agent-setup"], "enabled": False}
        self.assertEqual(self.findings(self.openspec_files("2.3.0", [rule])), [])
        findings = self.findings(self.openspec_files("2.2.0", [rule]))
        self.assertEqual(len(findings), 1)
        self.assertIn("pins OpenSpec 2.2.0", findings[0])
        self.assertIn("which installs 2.3.0", findings[0])

    def test_openspec_workflow_must_not_update_alone(self):
        findings = self.findings(self.openspec_files("2.3.0", []))
        self.assertEqual(len(findings), 1)
        self.assertIn("update the omp-agent-setup workflow reference alone", findings[0])

    def test_npm_openspec_pin_counts(self):
        rule = {"matchManagers": ["github-actions"], "matchPackageNames": ["glockyco/omp-agent-setup"], "enabled": False}
        files = {
            "renovate.json": renovate(packageRules=[rule]),
            "windows/npm/package.json": json.dumps({"dependencies": {"@fission-ai/openspec": "2.2.0"}}),
            "windows/npm/package-lock.json": "{}",
            "windows/npm/.npmrc": "min-release-age=3\n",
            ".github/workflows/check.yml": f"uses: glockyco/omp-agent-setup/.github/workflows/openspec.yml@{SHA}",
        }
        findings = self.findings(files)
        self.assertEqual(len(findings), 1)
        self.assertIn("windows/npm/package.json: pins OpenSpec 2.2.0", findings[0])


class SpecialEntryTest(unittest.TestCase):
    def test_submodules_and_symlinks_are_skipped(self):
        repository = Repository({"renovate.json": renovate(), "package.json": "{}", "pnpm-lock.yaml": "", "pnpm-workspace.yaml": "minimumReleaseAge: 4320\n"})
        try:
            root = repository.root
            commit = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=root, input=b"x", capture_output=True, check=True).stdout.decode().strip()
            subprocess.run(["git", "update-index", "--add", "--cacheinfo", f"160000,{commit},applications"], cwd=root, check=True)
            (root / "applications").mkdir()
            (root / "linked").symlink_to(root / "applications")
            subprocess.run(["git", "add", "linked"], cwd=root, check=True)
            self.assertEqual(repository.check(), [])
        finally:
            repository.close()


class DurationTest(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(duration_seconds("3 days"), 259200)
        self.assertEqual(duration_seconds("72h"), 259200)
        self.assertEqual(duration_seconds("P3D"), 259200)
        self.assertEqual(duration_seconds("1 week"), 604800)
        self.assertIsNone(duration_seconds("2026-01-01T00:00:00Z"))
        self.assertIsNone(duration_seconds("3 fortnights"))


if __name__ == "__main__":
    unittest.main()
