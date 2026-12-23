#!/usr/bin/env python3
"""Sync the public repositories table in README.md from the GitHub API."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Dinod-Methnula")
README_PATH = Path(__file__).resolve().parent.parent / "README.md"
START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"
MAX_REPOS = 20
EXCLUDED_REPOS = {"hasiimusicbot"}


def fetch_repos(username: str) -> list[dict]:
    url = f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{username}-profile-sync/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected GitHub API response: {data}")

    repos = [
        r for r in data
        if r.get("name", "").lower() != username.lower()
        and r.get("name", "").lower() not in EXCLUDED_REPOS
        and not r.get("archived")
    ]
    repos.sort(
        key=lambda r: (not bool(r.get("fork")), r.get("stargazers_count", 0), r.get("pushed_at", "")),
        reverse=True,
    )
    return repos[:MAX_REPOS]


def sanitize_cell(text: str | None) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip()).replace("|", "\\|")
    if len(clean) > 95:
        clean = clean[:92].rstrip() + "..."
    return clean or "—"


def build_table(repos: list[dict]) -> str:
    lines = [
        "| Repository | Type | Description | Language | Stars | Updated |",
        "| :--- | :---: | :--- | :---: | :---: | :---: |",
    ]
    for r in repos:
        name = r.get("name", "")
        html_url = r.get("html_url", f"https://github.com/{USERNAME}/{name}")
        kind = "Fork" if r.get("fork") else "Original"
        desc = sanitize_cell(r.get("description"))
        lang = sanitize_cell(r.get("language"))
        stars = int(r.get("stargazers_count", 0))
        updated = (r.get("pushed_at") or "")[:10] or "—"
        lines.append(f"| [**{name}**]({html_url}) | `{kind}` | {desc} | `{lang}` | {stars} | `{updated}` |")
    return "\n".join(lines)


def main() -> int:
    if not README_PATH.exists():
        print(f"README not found: {README_PATH}", file=sys.stderr)
        return 1

    content = README_PATH.read_text(encoding="utf-8")
    if START_MARKER not in content or END_MARKER not in content:
        print("Markers not found in README.md", file=sys.stderr)
        return 1

    repos = fetch_repos(USERNAME)
    table = build_table(repos)
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    replacement = f"{START_MARKER}\n\n{table}\n\n{END_MARKER}"
    updated = pattern.sub(replacement, content, count=1)

    if updated != content:
        README_PATH.write_text(updated, encoding="utf-8")
        print(f"Updated README.md with {len(repos)} repositories.")
    else:
        print(f"README.md already up to date ({len(repos)} repositories).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
