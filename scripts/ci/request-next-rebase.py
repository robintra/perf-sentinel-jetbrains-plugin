#!/usr/bin/env python3
"""Label the one Renovate pull request whose turn it is to be rebased onto main.

main only takes up-to-date branches, so each merge outdates every other pull request. Rebasing them
all would run a CI per pull request that the next merge throws away.
"""
import json
import os
import subprocess
import sys
from pathlib import Path


REBASE_LABEL = "rebase"  # Renovate's default rebaseLabel; it removes the label once it has rebased.


def next_rebase(pulls):
    """The number to rebase, or None while an up-to-date pull request holds the turn."""
    # Matured first, then those Renovate merges by itself, then the oldest.
    for pull in sorted(pulls, key=lambda p: (not p["matured"], not p["automerge"], p["number"])):
        if pull["behind"]:
            return pull["number"]
        if not pull["failed"]:
            return None
    return None


def can_progress(pulls):
    """Whether Renovate has a matured pull request to merge by itself, or to rebase towards that."""
    return any(p["matured"] and p["automerge"] and (p["behind"] or not p["failed"]) for p in pulls)


def has_failed(checks):
    # Every check, not only CI / Gate: Renovate merges nothing while any of them is red.
    return any(check["conclusion"] not in (None, "success", "neutral", "skipped") for check in checks)


def api(path, *args):
    result = subprocess.run(["gh", "api", path, *args], check=True, stdout=subprocess.PIPE, text=True)
    return json.loads(result.stdout)


def describe(repository, pull):
    sha = pull["head"]["sha"]
    statuses = api(f"repos/{repository}/commits/{sha}/status")["statuses"]
    checks = api(f"repos/{repository}/commits/{sha}/check-runs?per_page=100")["check_runs"]
    return {
        "number": pull["number"],
        "behind": api(f"repos/{repository}/compare/main...{sha}")["behind_by"] > 0,
        "failed": has_failed(checks),
        "matured": all(s["state"] == "success" for s in statuses if s["context"] == "renovate/stability-days"),
        "automerge": "**Automerge**: Enabled" in (pull["body"] or ""),
    }


def main(repository, hourly):
    pulls = [
        describe(repository, pull)
        for pull in api(f"repos/{repository}/pulls?state=open&base=main&per_page=100")
        if pull["user"]["type"] == "Bot"
        and pull["head"]["ref"].startswith("renovate/")
        and (pull["head"]["repo"] or {}).get("full_name") == repository
    ]
    for pull in pulls:
        print(pull)
    if hourly and not can_progress(pulls):
        print("No matured pull request can progress: skipping Renovate until the daily run.")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write("skip=true\n")
        return
    number = next_rebase(pulls)
    if number is None:
        print("No rebase to request.")
        return
    api(f"repos/{repository}/issues/{number}/labels", "-f", f"labels[]={REBASE_LABEL}")
    print(f"Requested the rebase of #{number}.")


if __name__ == "__main__":
    main(sys.argv[1], hourly=sys.argv[2] == "true")
