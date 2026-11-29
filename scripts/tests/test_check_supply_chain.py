import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[2]
CHECKER = REPOSITORY / "scripts" / "check-supply-chain.py"
DOTNET_INPUTS = (
    "src/dotnet/Directory.Build.props",
    "src/dotnet/Plugin.props",
    "src/dotnet/NuGet.Config",
    "src/dotnet/PerfSentinel.Rider/packages.lock.json",
    "src/dotnet/PerfSentinel.Rider.Tests/packages.lock.json",
    "src/dotnet/PerfSentinel.Rider.Tests/PerfSentinel.Rider.Tests.csproj",
)


def load_checker():
    spec = importlib.util.spec_from_file_location("check_supply_chain", CHECKER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CHECKER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CheckSupplyChainTest(unittest.TestCase):
    """Runs against a copy of the repository's real .NET inputs, then breaks one thing at a time."""

    def setUp(self):
        self.checker = load_checker()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for relative in DOTNET_INPUTS:
            (self.root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPOSITORY / relative, self.root / relative)
        self.write("build.gradle.kts", 'dependencies { implementation("com.example:lib:1.2.3") }\n')

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def replace(self, relative, old, new):
        text = (self.root / relative).read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.write(relative, text.replace(old, new, 1))

    def errors(self):
        errors = []
        self.checker.check_build_files(self.root, errors)
        self.checker.check_nuget(self.root, errors)
        return errors

    def assert_rejected(self, message):
        errors = self.errors()
        self.assertTrue(any(message in error for error in errors), errors)

    def test_the_repository_passes(self):
        errors = []
        self.checker.check_build_files(REPOSITORY, errors)
        self.checker.check_nuget(REPOSITORY, errors)
        self.assertEqual([], errors)

    def test_the_fixture_passes(self):
        self.assertEqual([], self.errors())

    def test_rejects_a_dynamic_version(self):
        self.write("build.gradle.kts", 'dependencies { implementation("com.example:lib:1.+") }\n')
        self.assert_rejected("dynamic version in build.gradle.kts")

    def test_rejects_a_prerelease_version(self):
        self.write("build.gradle.kts", 'dependencies { implementation("com.example:lib:2.0.0-rc1") }\n')
        self.assert_rejected("prerelease version in build.gradle.kts")

    def test_rejects_a_mutable_ide_version(self):
        self.write("build.gradle.kts", "intellijPlatform { create(type, latest()) }\n")
        self.assert_rejected("mutable IDE version in build.gradle.kts")

    def test_rejects_a_missing_nuget_lock(self):
        (self.root / "src/dotnet/PerfSentinel.Rider/packages.lock.json").unlink()
        self.assert_rejected("invalid or missing packages.lock.json")

    def test_rejects_a_nuget_package_without_a_sha512_content_hash(self):
        relative = "src/dotnet/PerfSentinel.Rider/packages.lock.json"
        lock = json.loads((self.root / relative).read_text(encoding="utf-8"))
        framework = next(iter(lock["dependencies"].values()))
        package = next(name for name, value in framework.items() if value["type"] != "Project")
        framework[package]["contentHash"] = "c2hvcnQ="
        self.write(relative, json.dumps(lock))
        self.assert_rejected(f"NuGet lock dependency {package} requires a SHA-512 contentHash")

    def test_rejects_a_lock_that_no_longer_matches_the_declarations(self):
        self.replace("src/dotnet/Plugin.props", "<SdkVersion>", "<SdkVersion>0.0.")
        self.assert_rejected("NuGet lock direct dependencies do not match project declarations")

    def test_rejects_an_unapproved_nuget_source(self):
        self.replace("src/dotnet/NuGet.Config", "https://api.nuget.org/v3/index.json", "https://nuget.example.test/v3/index.json")
        self.assert_rejected("unapproved NuGet source https://nuget.example.test/v3/index.json")

    def test_rejects_nuget_credentials(self):
        self.replace("src/dotnet/NuGet.Config", "</configuration>", "<packageSourceCredentials /></configuration>")
        self.assert_rejected("NuGet.Config must not contain credentials")

    def test_rejects_inherited_nuget_sources(self):
        self.replace("src/dotnet/NuGet.Config", "<clear />", "")
        self.assert_rejected("NuGet.Config must clear inherited sources")


if __name__ == "__main__":
    unittest.main()
