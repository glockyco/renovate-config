#!/usr/bin/env python3
"""Check that a repository follows the shared Renovate policy where Renovate cannot.

Renovate cannot hold back what lock file maintenance resolves, and it updates one
file at a time. This check reads a consumer's checkout and reports:

- lock files whose package manager neither enforces the three-day release age nor
  has lock file maintenance turned off,
- versions that Renovate would update in one file while another file must match.

Run it from the consumer's repository root. It exits 1 and prints one line per
finding, or exits 0 silently.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import tomllib
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

PRESET = "local>glockyco/renovate-config"
MINIMUM_AGE_SECONDS = 3 * 24 * 60 * 60
OPENSPEC_WORKFLOW = re.compile(
    r"glockyco/omp-agent-setup/\.github/workflows/openspec\.yml@([0-9a-f]{40})"
)
OPENSPEC_HOOK = re.compile(r"Expected OpenSpec (\d+\.\d+\.\d+)")
OPENSPEC_PACKAGE = "@fission-ai/openspec"


@dataclass(frozen=True)
class Lock:
    """A lock file that Renovate's lock file maintenance refreshes."""

    manager: str
    manifest: str


# Lock files of managers that support lock file maintenance, with the manifest
# Renovate needs beside them. A lock without its manifest is not extracted.
LOCKS = {
    "package-lock.json": Lock("npm", "package.json"),
    "npm-shrinkwrap.json": Lock("npm", "package.json"),
    "pnpm-lock.yaml": Lock("npm", "package.json"),
    "yarn.lock": Lock("npm", "package.json"),
    "bun.lock": Lock("bun", "package.json"),
    "bun.lockb": Lock("bun", "package.json"),
    "uv.lock": Lock("pep621", "pyproject.toml"),
    "pdm.lock": Lock("pep621", "pyproject.toml"),
    "poetry.lock": Lock("poetry", "pyproject.toml"),
    "Pipfile.lock": Lock("pipenv", "Pipfile"),
    "packages.lock.json": Lock("nuget", "*.*proj"),
    "Cargo.lock": Lock("cargo", "Cargo.toml"),
    "composer.lock": Lock("composer", "composer.json"),
    "Gemfile.lock": Lock("bundler", "Gemfile"),
    "mix.lock": Lock("mix", "mix.exs"),
    "pubspec.lock": Lock("pub", "pubspec.yaml"),
    "deno.lock": Lock("deno", "deno.json*"),
    "pixi.lock": Lock("pixi", "pixi.toml"),
    "flake.lock": Lock("nix", "flake.nix"),
}

# Managers that Renovate leaves off unless a repository enables them.
DISABLED_BY_DEFAULT = {"nix"}

UNITS = {
    "s": 1,
    "second": 1,
    "seconds": 1,
    "m": 60,
    "minute": 60,
    "minutes": 60,
    "h": 3600,
    "hour": 3600,
    "hours": 3600,
    "d": 86400,
    "day": 86400,
    "days": 86400,
    "w": 604800,
    "week": 604800,
    "weeks": 604800,
}


def duration_seconds(value: str) -> int | None:
    """Parse a relative duration such as `3 days`, `72h` or `P3D`."""
    text = value.strip().lower()
    iso = re.fullmatch(r"p(?:(\d+)w)?(?:(\d+)d)?(?:t(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?)?", text)
    if iso and any(iso.groups()):
        weeks, days, hours, minutes, seconds = (int(part or 0) for part in iso.groups())
        return (((weeks * 7 + days) * 24 + hours) * 60 + minutes) * 60 + seconds
    total = 0
    matched = False
    for amount, unit in re.findall(r"(\d+)\s*([a-z]+)", text):
        if unit not in UNITS:
            return None
        total += int(amount) * UNITS[unit]
        matched = True
    leftover = re.sub(r"\d+\s*[a-z]+", "", text).strip(" ,")
    return total if matched and not leftover else None


class Checkout:
    def __init__(self, root: Path) -> None:
        self.root = root
        listed = subprocess.run(
            ["git", "ls-files", "--stage", "-z"], cwd=root, check=True, capture_output=True
        ).stdout.decode()
        # Keep regular files. Submodules and symbolic links have no content of this repository to read.
        self.files = sorted(
            entry.split("\t", 1)[1]
            for entry in listed.split("\0")
            if entry and entry.split(" ", 1)[0] in ("100644", "100755")
        )
        self.file_set = set(self.files)

    def text(self, name: str) -> str | None:
        if name not in self.file_set:
            return None
        return (self.root / name).read_text(encoding="utf-8", errors="replace")

    def nearest(self, directory: str, name: str) -> str | None:
        """Find `name` in `directory` or the closest parent directory."""
        current = PurePosixPath(directory)
        while True:
            candidate = str(current / name) if str(current) != "." else name
            if candidate in self.file_set:
                return candidate
            if str(current) == ".":
                return None
            current = current.parent


def renovate_config(checkout: Checkout) -> tuple[str | None, dict]:
    for name in ("renovate.json", ".github/renovate.json", ".renovaterc.json", ".renovaterc"):
        text = checkout.text(name)
        if text is not None:
            return name, json.loads(text)
    return None, {}


def name_matches(patterns: list[str], name: str) -> bool:
    """Match a name like Renovate: globs and /regex/, with `!` patterns excluding."""

    def one(pattern: str) -> bool:
        if len(pattern) > 1 and pattern.startswith("/") and pattern.endswith("/"):
            return re.search(pattern[1:-1], name) is not None
        return fnmatch.fnmatchcase(name, pattern)

    positive = [pattern for pattern in patterns if not pattern.startswith("!")]
    negative = [pattern[1:] for pattern in patterns if pattern.startswith("!")]
    if any(one(pattern) for pattern in negative):
        return False
    return not positive or any(one(pattern) for pattern in positive)


# Matchers this check models. A rule with any other matcher may apply more narrowly
# than the check can tell, so it never counts as turning an update off.
MODELLED_MATCHERS = {"matchManagers", "matchUpdateTypes", "matchFileNames", "matchDepNames", "matchPackageNames"}


def rule_matches(rule: dict, manager: str, update_type: str, path: str, dependency: str = "") -> bool:
    if {key for key in rule if key.startswith("match")} - MODELLED_MATCHERS:
        return False
    managers = rule.get("matchManagers")
    if managers is not None and manager not in managers:
        return False
    update_types = rule.get("matchUpdateTypes")
    if update_types is not None and update_type not in update_types:
        return False
    file_names = rule.get("matchFileNames")
    if file_names is not None and not any(fnmatch.fnmatchcase(path, pattern) for pattern in file_names):
        return False
    for key in ("matchDepNames", "matchPackageNames"):
        patterns = rule.get(key)
        # Lock file maintenance has no dependency, so a name matcher never selects it.
        if patterns is not None and not (dependency and name_matches(patterns, dependency)):
            return False
    return True


def disabled(config: dict, manager: str, update_type: str, path: str, dependency: str = "") -> bool:
    """Whether the consumer configuration turns this update off."""
    if update_type == "lockFileMaintenance" and config.get("lockFileMaintenance", {}).get("enabled") is False:
        return True
    enabled_managers = config.get("enabledManagers")
    if enabled_managers is not None and manager not in enabled_managers:
        return True
    manager_enabled = config.get(manager, {}).get("enabled")
    if manager_enabled is None:
        manager_enabled = manager not in DISABLED_BY_DEFAULT or (
            enabled_managers is not None and manager in enabled_managers
        )
    if not manager_enabled:
        return True
    result = False
    for rule in config.get("packageRules", []):
        if "enabled" in rule and rule_matches(rule, manager, update_type, path, dependency):
            result = not rule["enabled"]
    return result


def toml_value(text: str, table: list[str], key: str):
    data = tomllib.loads(text)
    for part in table:
        data = data.get(part, {})
        if not isinstance(data, dict):
            return None
    return data.get(key)


def yaml_scalar(text: str, key: str) -> str | None:
    """Read a top-level scalar from a YAML file without a YAML parser."""
    match = re.search(rf"^{re.escape(key)}:\s*(['\"]?)([^'\"\n#]+)\1\s*(?:#.*)?$", text, re.MULTILINE)
    return match.group(2).strip() if match else None


def ini_value(text: str, key: str) -> str | None:
    match = re.search(rf"^\s*{re.escape(key)}\s*=\s*(\S+)\s*$", text, re.MULTILINE)
    return match.group(1) if match else None


def release_age_gate(checkout: Checkout, lock: str) -> tuple[int | None, str]:
    """Return the configured minimum age in seconds and where it was looked for."""
    directory = str(PurePosixPath(lock).parent)
    name = PurePosixPath(lock).name
    if name in ("package-lock.json", "npm-shrinkwrap.json"):
        npmrc = checkout.nearest(directory, ".npmrc")
        value = ini_value(checkout.text(npmrc), "min-release-age") if npmrc else None
        return (int(value) * 86400 if value and value.isdigit() else None), "min-release-age in .npmrc"
    if name == "pnpm-lock.yaml":
        workspace = checkout.nearest(directory, "pnpm-workspace.yaml")
        value = yaml_scalar(checkout.text(workspace), "minimumReleaseAge") if workspace else None
        if value is None:
            npmrc = checkout.nearest(directory, ".npmrc")
            value = ini_value(checkout.text(npmrc), "minimum-release-age") if npmrc else None
        return (int(value) * 60 if value and value.isdigit() else None), "minimumReleaseAge in pnpm-workspace.yaml"
    if name == "yarn.lock":
        yarnrc = checkout.nearest(directory, ".yarnrc.yml")
        value = yaml_scalar(checkout.text(yarnrc), "npmMinimalAgeGate") if yarnrc else None
        if value is None:
            return None, "npmMinimalAgeGate in .yarnrc.yml"
        return (int(value) * 60 if value.isdigit() else duration_seconds(value)), "npmMinimalAgeGate in .yarnrc.yml"
    if name in ("bun.lock", "bun.lockb"):
        bunfig = checkout.nearest(directory, "bunfig.toml")
        value = toml_value(checkout.text(bunfig), ["install"], "minimumReleaseAge") if bunfig else None
        return (value if isinstance(value, int) else None), "[install] minimumReleaseAge in bunfig.toml"
    if name == "uv.lock":
        value = None
        for config, table in ((f"{directory}/uv.toml" if directory != "." else "uv.toml", []),
                              (f"{directory}/pyproject.toml" if directory != "." else "pyproject.toml", ["tool", "uv"])):
            text = checkout.text(config)
            if text is not None:
                value = toml_value(text, table, "exclude-newer")
                if value is not None:
                    break
        return (duration_seconds(value) if isinstance(value, str) else None), "a relative exclude-newer for uv"
    return None, ""


def manifest_present(checkout: Checkout, lock: str, pattern: str) -> bool:
    directory = PurePosixPath(lock).parent
    return any(
        PurePosixPath(name).parent == directory and fnmatch.fnmatch(PurePosixPath(name).name, pattern)
        for name in checkout.files
    )


def check_release_age(checkout: Checkout, config: dict) -> list[str]:
    findings = []
    for name in checkout.files:
        lock = LOCKS.get(PurePosixPath(name).name)
        if lock is None or not manifest_present(checkout, name, lock.manifest):
            continue
        if "node_modules/" in name:
            continue
        if disabled(config, lock.manager, "lockFileMaintenance", name):
            continue
        seconds, gate = release_age_gate(checkout, name)
        if seconds is not None and seconds >= MINIMUM_AGE_SECONDS:
            continue
        if gate:
            findings.append(
                f"{name}: lock file maintenance can resolve releases younger than 3 days. Set {gate} to at least 3 days."
            )
        else:
            findings.append(
                f"{name}: the {lock.manager} manager cannot hold back new releases. Disable its lock file maintenance in a "
                "package rule whose description gives this reason."
            )
    return findings


NIX_SDK_VERSION = re.compile(r"(?i)\b\w*sdk\w*\s*=\s*\"(\d+\.\d+\.\d+)\"")


def check_dotnet_sdk(checkout: Checkout, config: dict) -> list[str]:
    findings = []
    nix_pins = {
        other: NIX_SDK_VERSION.findall(checkout.text(other) or "")
        for other in checkout.files
        if other.endswith(".nix")
    }
    nix_pins = {other: versions for other, versions in nix_pins.items() if versions}
    for name in checkout.files:
        if PurePosixPath(name).name != "global.json":
            continue
        version = json.loads(checkout.text(name)).get("sdk", {}).get("version")
        if not version or not nix_pins:
            continue
        for other, versions in sorted(nix_pins.items()):
            for pinned in versions:
                if pinned != version:
                    findings.append(f"{name}: selects .NET SDK {version}, but {other} installs {pinned}. Change both together.")
        if not disabled(config, "nuget", "patch", name, "dotnet-sdk"):
            findings.append(
                f"{name}: Renovate updates the .NET SDK here alone, but {', '.join(sorted(nix_pins))} installs a pinned SDK. "
                "Disable dotnet-sdk updates and change both files together."
            )
    return findings


# pnpm 11 removed these workspace settings in favour of `allowBuilds`.
REMOVED_BUILD_SETTINGS = ("onlyBuiltDependencies", "onlyBuiltDependenciesFile", "neverBuiltDependencies", "ignoredBuiltDependencies")
# pnpm 11 reads only authentication and registry settings from `.npmrc`.
NPMRC_AUTH = re.compile(
    r"^(registry|@[^:]+:registry|//.*|_auth\w*|always-auth|email|ca|cafile|cert|key|strict-ssl|proxy|https-proxy|no-proxy|noproxy|local-address)$"
)


def check_pnpm(checkout: Checkout) -> list[str]:
    manifest = checkout.text("package.json")
    if manifest is None:
        return []
    pinned = re.fullmatch(r"pnpm@(\d+)\..*", json.loads(manifest).get("packageManager", ""))
    if not pinned:
        return []
    major = int(pinned.group(1))
    findings = []
    if major >= 11:
        workspace = checkout.text("pnpm-workspace.yaml") or ""
        for setting in REMOVED_BUILD_SETTINGS:
            if re.search(rf"^{setting}:", workspace, re.MULTILINE):
                findings.append(
                    f"pnpm-workspace.yaml: pnpm {major} no longer reads {setting}. Approve build scripts with allowBuilds."
                )
        for key in re.findall(r"^\s*([^#;\s=][^=\s]*)\s*=", checkout.text(".npmrc") or "", re.MULTILINE):
            if not NPMRC_AUTH.match(key):
                findings.append(
                    f".npmrc: pnpm {major} reads only authentication and registry settings here, so it ignores {key}. "
                    "Move it to pnpm-workspace.yaml."
                )
    if major >= 12:
        for name in checkout.files:
            if not name.endswith(".nix"):
                continue
            for old in re.findall(r"\bpnpm_(\d+)\b", checkout.text(name) or ""):
                if int(old) < 11:
                    findings.append(
                        f"{name}: pnpm {old} cannot switch to the pnpm {major} that package.json pins, because it skips "
                        "the install script of pnpm's native binary. Use pnpm 11 or newer."
                    )
    return findings


def openspec_cli(sha: str) -> str:
    url = f"https://raw.githubusercontent.com/glockyco/omp-agent-setup/{sha}/package.json"
    with urllib.request.urlopen(url, timeout=30) as response:
        manifest = json.load(response)
    return manifest["devDependencies"][OPENSPEC_PACKAGE]


def check_openspec(checkout: Checkout, config: dict, cli_for=openspec_cli) -> list[str]:
    references = {
        (name, match)
        for name in checkout.files
        if name.startswith(".github/workflows/")
        for match in OPENSPEC_WORKFLOW.findall(checkout.text(name) or "")
    }
    pins = []
    for name in checkout.files:
        if "node_modules/" in name:
            continue
        text = checkout.text(name) or ""
        pins += [(name, version) for version in OPENSPEC_HOOK.findall(text)]
        if PurePosixPath(name).name == "package.json" and OPENSPEC_PACKAGE in text:
            manifest = json.loads(text)
            for section in ("dependencies", "devDependencies"):
                version = manifest.get(section, {}).get(OPENSPEC_PACKAGE)
                if version:
                    pins.append((name, version))
    if not references or not pins:
        return []
    findings = []
    for workflow, sha in sorted(references):
        cli = cli_for(sha)
        for name, version in sorted(set(pins)):
            if version != cli:
                findings.append(
                    f"{name}: pins OpenSpec {version}, but {workflow} runs the omp-agent-setup workflow at {sha[:7]}, "
                    f"which installs {cli}. Move them together."
                )
        if not disabled(config, "github-actions", "minor", workflow, "glockyco/omp-agent-setup"):
            findings.append(
                f"{workflow}: Renovate can update the omp-agent-setup workflow reference alone, away from the OpenSpec "
                "version the hooks or hosts pin. Disable that dependency and move it with the pins."
            )
    return findings


def check(root: Path, cli_for=openspec_cli) -> list[str]:
    checkout = Checkout(root)
    name, config = renovate_config(checkout)
    if name is None:
        return ["No Renovate configuration found."]
    if PRESET not in config.get("extends", []):
        return [f"{name}: extend {PRESET}."]
    return (
        check_release_age(checkout, config)
        + check_dotnet_sdk(checkout, config)
        + check_pnpm(checkout)
        + check_openspec(checkout, config, cli_for)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", type=Path)
    findings = check(parser.parse_args().root.resolve())
    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
