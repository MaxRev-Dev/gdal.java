#!/usr/bin/env python3
"""Ensure release artifacts came from successful CI of the checked-out commit."""
import json
import sys


def validate_ci_run(run, repository, commit):
    checks = (
        (run.get("repository", {}).get("full_name", "").lower() == repository.lower(), "repository"),
        (run.get("head_repository", {}).get("full_name", "").lower() == repository.lower(), "head repository"),
        (run.get("head_sha") == commit, "commit"),
        (run.get("head_branch") == "main", "branch"),
        (run.get("path") == ".github/workflows/ci.yml", "workflow"),
        (run.get("event") in ("push", "workflow_dispatch"), "event"),
        (run.get("status") == "completed" and run.get("conclusion") == "success", "result"),
    )
    for valid, label in checks:
        if not valid:
            raise ValueError("CI run does not match the release " + label)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as source:
        validate_ci_run(json.load(source), sys.argv[2], sys.argv[3])
    print("Verified successful same-commit CI run")
