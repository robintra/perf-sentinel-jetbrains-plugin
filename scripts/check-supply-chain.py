#!/usr/bin/env python3
"""Fail-closed offline checks for build inputs: no floating or prerelease version in a build
file, and NuGet restores only locked, hashed packages from nuget.org. Which version is pinned is
Renovate's to move."""

import argparse
import base64
import binascii
import fnmatch
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree


PRERELEASE = re.compile(
    r"(?i)(?:^|[.\-_])(alpha|beta|eap|milestone|preview|rc|snapshot|nightly|m\d+)(?:[.\-_\d]|$)"
)
DYNAMIC = re.compile(
    r"(?i)(?:\d+\.\+|latest\.(?:release|integration)|\bSNAPSHOT\b|(?<![\w\"])[\[(]\d[\w., +*\-]*[])])"
)
MUTABLE_IDE = re.compile(r"(?i)(?:\b(?:latest|recommended)\s*\(|LATEST-EAP-SNAPSHOT)")
REQUIRED_NUGET_LOCKS = (
    "src/dotnet/PerfSentinel.Rider/packages.lock.json",
    "src/dotnet/PerfSentinel.Rider.Tests/packages.lock.json",
)
OFFICIAL_NUGET = "https://api.nuget.org/v3/index.json"


class DuplicateKey(ValueError):
    pass


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKey(f"duplicate key {key}")
        result[key] = value
    return result


def read_json(path, errors):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, json.JSONDecodeError, DuplicateKey) as exc:
        errors.append(f"invalid or missing {path.name}: {exc}")
        return {}


def check_build_files(root, errors):
    suffixes = {".gradle", ".kts", ".toml", ".csproj", ".props"}
    ignored = {".git", ".gradle", ".idea", ".intellijPlatform", "build", "graphify-out"}
    for path in root.rglob("*"):
        # osv-scanner.toml pins no dependency: it names the exact affected versions an exception covers.
        if not path.is_file() or path.suffix not in suffixes or ignored.intersection(path.parts) or path.name == "osv-scanner.toml":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if DYNAMIC.search(text):
            errors.append(f"dynamic version in {path.relative_to(root).as_posix()}")
        if PRERELEASE.search(text):
            errors.append(f"prerelease version in {path.relative_to(root).as_posix()}")
        if MUTABLE_IDE.search(text):
            errors.append(f"mutable IDE version in {path.relative_to(root).as_posix()}")


def parse_nuget_locks(root, errors):
    packages = set()
    direct = {}
    for relative in REQUIRED_NUGET_LOCKS:
        path = root / relative
        data = read_json(path, errors)
        if set(data) != {"version", "dependencies"} or type(data.get("version")) is not int or data.get("version") != 1 or type(data.get("dependencies")) is not dict:
            errors.append(f"invalid NuGet lock: {relative}")
            continue
        for framework, dependencies in data["dependencies"].items():
            if type(framework) is not str or type(dependencies) is not dict:
                errors.append(f"invalid NuGet lock framework: {relative}")
                continue
            for package, value in dependencies.items():
                packages.add(package)
                if type(value) is not dict or value.get("type") not in {"Direct", "Transitive", "Project"}:
                    errors.append(f"invalid NuGet lock dependency {package}")
                    continue
                allowed = {
                    "Direct": {"type", "requested", "resolved", "contentHash", "dependencies"},
                    "Transitive": {"type", "resolved", "contentHash", "dependencies"},
                    "Project": {"type", "dependencies"},
                }[value["type"]]
                if set(value) - allowed or ("dependencies" in value and type(value["dependencies"]) is not dict):
                    errors.append(f"invalid NuGet lock dependency {package}")
                if value["type"] != "Project":
                    content_hash = value.get("contentHash")
                    resolved = value.get("resolved")
                    if type(resolved) is not str:
                        errors.append(f"invalid NuGet resolved version for {package}")
                    elif PRERELEASE.search(resolved):
                        errors.append(f"prerelease in NuGet lock: {package}:{resolved}")
                    elif DYNAMIC.search(resolved):
                        errors.append(f"dynamic version in NuGet lock: {package}:{resolved}")
                    try:
                        decoded = base64.b64decode(content_hash, validate=True) if type(content_hash) is str else b""
                    except (binascii.Error, ValueError):
                        decoded = b""
                    if len(decoded) != 64:
                        errors.append(f"NuGet lock dependency {package} requires a SHA-512 contentHash")
                if value["type"] == "Direct":
                    if type(value.get("requested")) is not str:
                        errors.append(f"NuGet direct dependency {package} has no requested version")
                    direct[(relative, package)] = value.get("resolved")
    return packages, direct


def package_reference_version(props, package):
    """A missing entry must name itself, not surface as an AttributeError on None."""
    element = props.find(f'.//PackageReference[@Include="{package}"]')
    if element is None:
        raise ValueError(f"Directory.Build.props has no PackageReference for {package}")
    version = element.get("Version")
    if version is None:
        raise ValueError(f"PackageReference for {package} has no Version attribute")
    return version


def nuget_declared_direct(root):
    result = {}
    props = ElementTree.parse(root / "src/dotnet/Directory.Build.props")
    sdk = ElementTree.parse(root / "src/dotnet/Plugin.props").findtext(".//SdkVersion")
    common = package_reference_version(props, "Microsoft.NETFramework.ReferenceAssemblies")
    patched_memory = package_reference_version(props, "Microsoft.Bcl.Memory")
    rider = "src/dotnet/PerfSentinel.Rider/packages.lock.json"
    tests = "src/dotnet/PerfSentinel.Rider.Tests/packages.lock.json"
    result[(rider, "JetBrains.Rider.SDK")] = sdk
    result[(rider, "Microsoft.NETFramework.ReferenceAssemblies")] = common
    result[(rider, "Microsoft.Bcl.Memory")] = patched_memory
    result[(tests, "JetBrains.ReSharper.SDK.Tests")] = sdk
    result[(tests, "Microsoft.NETFramework.ReferenceAssemblies")] = common
    result[(tests, "Microsoft.Bcl.Memory")] = patched_memory
    test_project = ElementTree.parse(root / "src/dotnet/PerfSentinel.Rider.Tests/PerfSentinel.Rider.Tests.csproj")
    for package in ("Microsoft.NET.Test.Sdk", "NUnit3TestAdapter", "coverlet.collector"):
        reference = test_project.find(f'.//PackageReference[@Include="{package}"]')
        if reference is not None:
            result[(tests, package)] = reference.get("Version")
    return result


def mapping_matches(pattern, package):
    return fnmatch.fnmatchcase(package.lower(), pattern.lower())


def check_nuget(root, errors):
    packages, direct = parse_nuget_locks(root, errors)
    try:
        expected_direct = nuget_declared_direct(root) if (root / "src/dotnet/Directory.Build.props").is_file() else {}
    except (OSError, ElementTree.ParseError, AttributeError):
        errors.append("unable to parse direct NuGet declarations")
        expected_direct = {}
    if direct != expected_direct:
        errors.append("NuGet lock direct dependencies do not match project declarations")

    config = root / "src/dotnet/NuGet.Config"
    try:
        tree = ElementTree.parse(config)
    except (OSError, ElementTree.ParseError):
        errors.append("invalid or missing NuGet.Config")
        return
    xml = tree.getroot()
    if xml.tag != "configuration" or any(child.tag not in {"packageSources", "packageSourceMapping"} for child in xml):
        errors.append("NuGet.Config has unknown or unsafe sections")
    if xml.find("packageSourceCredentials") is not None or any("credential" in node.tag.lower() for node in xml.iter()):
        errors.append("NuGet.Config must not contain credentials")
    sources_node = xml.find("packageSources")
    source_children = list(sources_node) if sources_node is not None else []
    if not source_children or source_children[0].tag != "clear" or len([node for node in source_children if node.tag == "clear"]) != 1:
        errors.append("NuGet.Config must clear inherited sources")
    sources = {
        node.get("key", ""): node.get("value", "")
        for node in source_children
        if node.tag == "add" and set(node.attrib) <= {"key", "value", "protocolVersion"}
    }
    source_keys = [node.get("key", "") for node in source_children if node.tag == "add"]
    for key in {value for value in source_keys if source_keys.count(value) > 1}:
        errors.append(f"duplicate NuGet source key {key}")
    approved = [OFFICIAL_NUGET]
    if set(sources.values()) != set(approved) or len(sources) != len(approved):
        errors.append("NuGet.Config sources must be exactly nuget.org")
        for value in set(sources.values()) - set(approved):
            errors.append(f"unapproved NuGet source {value}")
    mapping_node = xml.find("packageSourceMapping")
    mappings = {}
    mapping_keys = []
    if mapping_node is None:
        errors.append("NuGet.Config requires packageSourceMapping")
    else:
        for source in mapping_node:
            if source.tag != "packageSource" or set(source.attrib) != {"key"} or source.get("key") not in sources:
                errors.append("NuGet.Config has invalid package source mapping")
                continue
            mapping_keys.append(source.get("key"))
            patterns = [node.get("pattern", "") for node in source if node.tag == "package" and set(node.attrib) == {"pattern"}]
            if not patterns or any(not pattern for pattern in patterns):
                errors.append("NuGet.Config has empty package source mapping")
            mappings[source.get("key")] = patterns
            for pattern in {value for value in patterns if patterns.count(value) > 1}:
                errors.append(f"duplicate NuGet mapping pattern {pattern}")
        for key in {value for value in mapping_keys if mapping_keys.count(value) > 1}:
            errors.append(f"duplicate NuGet mapping key {key}")
    seen_patterns = {}
    for source, patterns in mappings.items():
        for pattern in patterns:
            other = seen_patterns.setdefault(pattern.lower(), source)
            if other != source:
                errors.append(f"ambiguous NuGet mapping pattern {pattern}")
    for package in packages:
        matched = [source for source, patterns in mappings.items() if any(mapping_matches(pattern, package) for pattern in patterns)]
        if len(matched) > 1:
            errors.append(f"ambiguous NuGet mapping for {package}")
        elif not matched:
            errors.append(f"NuGet package has no source mapping: {package}")
    if sources != {"nuget.org": OFFICIAL_NUGET} or mappings != {"nuget.org": ["*"]}:
        errors.append("NuGet.Config keys and mapping patterns do not match the closed repository policy")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args().root.resolve()
    errors = []
    check_build_files(root, errors)
    check_nuget(root, errors)
    if errors:
        print("\n".join(f"error: {error}" for error in errors), file=sys.stderr)
        return 1
    print("Build inputs are pinned, locked and stable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
