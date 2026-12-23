# Dependency update policy

Renovate owns Gradle dependencies and plugins, the Gradle wrapper, JetBrains IDE and SDK versions,
RDGen, Rider NuGet packages and their lock files. Renovate also owns GitHub Actions, the tool images
the workflows run, the JDK build recorded in `.java-version`, and its own image in
`.github/workflows/renovate.yml`. Dependabot keeps GitHub-native security alerts; it opens no version
update. Renovate runs self-hosted from `main` in `.github/workflows/renovate.yml`, never on a pull
request, with a GitHub App token held by the `renovate` environment.

## Update rules

Renovate checks after every push to `main` and once a day, whenever GitHub starts the
workflow's cron. In between, hourly runs start it only when a matured pull request can merge or be
rebased. It has no time window of its own, because GitHub starts this repository's crons hours late.
Ordinary minor and patch updates
are grouped: NuGet and tool updates together, Gradle updates together. Every JetBrains IDE gets its
own pull request, so an IDE that breaks the build holds back no other. Major updates remain separate. The Rider IDE and the Rider and
ReSharper SDKs move together in one pull request, because the IDE and the SDK must match.

GitHub Actions updates carry the same automerge eligibility as ordinary Gradle and NuGet updates.
Each action is pinned to a full commit SHA followed by a `# vX.Y.Z` comment naming its release: Renovate
skips a bare SHA, so the comment is what it reads and moves (`zizmorcore/zizmor-action` alone stays
bare, moved by hand). The tests in `scripts/tests` check that the comment is there, never which SHA:
that is Renovate's to move, so a matured bump merges unattended once `CI / Gate` is green. Ruff and
actionlint run from their official images, pinned as `tag@digest`, which Renovate moves together. `step-security/harden-runner` and
`actions/create-github-app-token` are the exception: they run inside the Renovate job itself,
holding or minting the App key, and `CI / Gate` never exercises that workflow, so a dedicated rule
keeps them off automerge entirely.

`main` only takes up-to-date branches, so each merge outdates every other pull request. Rebases go
one at a time: `rebaseWhen` is `conflicted`, and before each run `scripts/ci/request-next-rebase.py`
puts the `rebase` label on a single outdated pull request, matured ones first, then those that
automerge, then the oldest. An up-to-date pull request holds the turn until it merges or one
of its checks fails. Ticking a pull request's rebase box still jumps the queue.

Only stable releases are eligible, and stable releases are eligible immediately: Renovate opens their
pull request at once, held by a `renovate/stability-days` pending check that Renovate itself posts —
the platform does not provide it — rather than a delayed pull request. Minor,
patch and digest updates merge on their own once seven days old, and only when `CI / Gate` is
green: Renovate merges the pull request itself, on its next run after both conditions hold,
normally within the hour. The daily run is what turns the stability check green. GitHub's native auto-merge is deliberately unused for this — it merges as
soon as required checks pass and cannot be made to wait on the seven-day stability check, so
`platformAutomerge` stays `false`. The Dependency Dashboard issue lists anything Renovate is holding
back. Major updates are always merged by a maintainer, as are the Rider group, the
Renovate image, and the actions that run inside the Renovate job itself — `renovatebot/github-action`,
`step-security/harden-runner`, `actions/create-github-app-token` — the dependencies excluded from
automerge above. Prereleases such as alpha, beta, RC, EAP, preview, nightly, and snapshot builds are
rejected unless a separate compatibility decision changes the declared product matrix.

JetBrains IDE and SDK updates stay within the declared 2025.3 or 2026.2 compatibility line. The
Rider test collector skips Coverlet 8.x and 10.0.x because the project still uses JetBrains' `net472` test
host: those target modern .NET only and cannot run there. 10.1.0 brought `netstandard2.0` back. `Microsoft.Bcl.Memory`
stays on the 9.0 line: JetBrains 2025.3 pins the vulnerable 9.0.0 exactly, and the override only
moves it to a patched 9.0 build rather than away from the line the IDE loads. The jsoup constraint in
`settings.gradle.kts` is a floor the build classpath keeps above known advisories; Renovate leaves
it alone, and only a new advisory from the security audit moves it.

The Kotlin Gradle plugin stays on 2.4. The plugin does not bundle the Kotlin standard library and
runs on the one each IDE ships, and Kotlin 2.5 compiles suspend functions against
`kotlin.coroutines.jvm.internal.TailCallAsyncStackTraceEntryKt`, which the 2025.3 IDEs lack: the
Plugin Verifier rejects the build. The rule goes once the oldest supported IDE ships that class.

Lock file maintenance is disabled. Gradle has no locks, and the NuGet locks change only with a
declared version, which Renovate's NuGet manager already rewrites them for: every dependency is
pinned exactly and NuGet resolves transitive dependencies to their lowest matching version, so a
scheduled refresh would only reproduce them.

## Review

Renovate runs no repository command: its global configuration allows none, and no update needs one.
Versions are pinned in the manifests themselves; Gradle resolves transitive dependencies from those
pins, and only the NuGet restore is locked, by `packages.lock.json`, which Renovate's NuGet manager
rewrites. `scripts/check-supply-chain.py` is an offline gate on what Renovate cannot judge: it rejects
a dynamic, prerelease or mutable IDE version in a build file, and a NuGet lock that is unhashed, stale
against the project declarations, or restored from anywhere but nuget.org.

In CI, CodeQL and the Security Audit, `scripts/ci/gradle-retry.sh`, the Windows builds and the dependency submission load
`scripts/ci/maven-central-mirror.init.gradle`, which puts Google's official Maven Central mirror
(`maven-central.storage-download.googleapis.com`) ahead of the declared repositories and in place of
Maven Central itself, because `repo.maven.apache.org` rate-limits the hosted runners with
`429 Too Many Requests`. The mirror serves the same coordinates and Gradle verifies no checksums either way, so it is trusted as Central is;
anything it lacks is looked up in the other declared repositories, never on Central, so a version the
mirror has not synced yet fails in CI until it has. Developer builds and the release
workflows do not load it. A `429` that still gets through is retried after two, then four minutes.

Dependabot reads the Gradle graph that `dependency-submission.yml` submits. That graph leaves out the
`testUi` configurations the IntelliJ Platform Gradle Plugin adds on its own: no task runs them, and
their `ide-starter` classpath once raised every alert the repository had.

Renovate's custom JetBrains manager reads the official JetBrains product release service for every
IDE version embedded in the Gradle build. Its NuGet manager covers SDK-style project files and
`packages.lock.json`; its Gradle managers cover `settings.gradle.kts`, `gradle/libs.versions.toml`,
RDGen and plugins. Custom managers move the Qodana image in `qodana.yml`, the scanners and linters the
workflows configure or run, and the Gradle wrapper: they read the version and its
`distributionSha256Sum` from `gradle/wrapper/gradle-wrapper.properties` and take the new checksum
from the `checksum` field of `https://services.gradle.org/versions/all`. The built-in `gradle-wrapper`
manager writes that checksum only when it may run `gradlew`, so it left a stale one behind each time.

The default branch ruleset requires signed commits, and Renovate's branches satisfy it only because
`platformCommit` defaults to `auto` and promotes itself to signed for a GitHub App installation
token; if that default ever regressed, every Renovate branch would be rejected at push, and a dry run
cannot reveal it, since it never pushes.

## The JDK pin

Every `actions/setup-java` step reads `java-version-file: .java-version`, so one file holds the
build the whole matrix compiles with. The pin is not cosmetic: the IntelliJ Platform Gradle Plugin
stamps the resolved JVM into `Build-JVM` in each jar manifest, so a floating `java-version: "21"`
makes two builds of the same commit differ and the Windows reproducibility comparison fail.

The pinned value is an Adoptium semver string, such as `21.0.12+8.0.LTS`, not the release name
`21.0.12+8`: for Temurin, `setup-java` resolves against the same namespace Renovate's `java-version`
datasource reads, so the two agree without any transform. Adoptium folds an interim rebuild into the
build metadata, publishing `21.0.12.1+1` as `21.0.12+101.0.LTS`, which is why the manager declares
`loose` versioning rather than `semver`. Semver ordering ignores build metadata and would call those
two releases equal, exactly the drift that broke the reproducibility comparison in the first place.
A package rule holds the JDK on the Java 21 line the IntelliJ Platform targets.
