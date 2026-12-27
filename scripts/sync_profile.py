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
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
BADGES_START = "<!-- STATS_BADGES:START -->"
BADGES_END = "<!-- STATS_BADGES:END -->"
MAX_REPOS = 20
EXCLUDED_REPOS = {"hasiimusicbot"}


def _github_get(url: str) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-sync/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_user_stats(username: str) -> tuple[int, int]:
    profile = _github_get(f"https://api.github.com/users/{username}")
    all_repos = _github_get(f"https://api.github.com/users/{username}/repos?per_page=100&type=owner")
    followers = int(profile.get("followers", 0)) if isinstance(profile, dict) else 0
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in all_repos) if isinstance(all_repos, list) else 0
    return followers, total_stars


def _render_badge_svg(label: str, value: str, value_color: str, label_color: str = "#09090f") -> str:
    label_w = max(72, len(label) * 8 + 26)
    val_w = max(34, len(value) * 9 + 20)
    total_w = label_w + val_w
    label_x = label_w / 2
    val_x = label_w + val_w / 2
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="28" role="img" aria-label="{label}: {value}">'
        f'<title>{label}: {value}</title>'
        f'<g shape-rendering="crispEdges">'
        f'<rect width="{label_w}" height="28" fill="{label_color}"/>'
        f'<rect x="{label_w}" width="{val_w}" height="28" fill="{value_color}"/>'
        f'</g>'
        f'<g fill="#ffffff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        f'text-rendering="geometricPrecision" font-size="100">'
        f'<text transform="scale(.1)" x="{label_x * 10:.0f}" y="175" letter-spacing="8">{label}</text>'
        f'<text transform="scale(.1)" x="{val_x * 10:.0f}" y="175" font-weight="bold">{value}</text>'
        f'</g></svg>\n'
    )


def build_stats_badges(username: str, followers: int, total_stars: int) -> str:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "badge-followers.svg").write_text(
        _render_badge_svg("FOLLOWERS", str(followers), "#312e81"), encoding="utf-8"
    )
    (ASSETS_DIR / "badge-stars.svg").write_text(
        _render_badge_svg("TOTAL STARS", str(total_stars), "#4c1d95"), encoding="utf-8"
    )
    return "\n".join([
        f'<a href="https://github.com/{username}?tab=followers"><img src="./assets/badge-followers.svg" alt="GitHub followers" /></a>',
        f'<a href="https://github.com/{username}?tab=repositories"><img src="./assets/badge-stars.svg" alt="Total GitHub stars" /></a>',
    ])


def fetch_repos(username: str) -> list[dict]:
    data = _github_get(f"https://api.github.com/users/{username}/repos?per_page=100&sort=updated")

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

    if BADGES_START in updated and BADGES_END in updated:
        followers, total_stars = fetch_user_stats(USERNAME)
        badges_block = f"{BADGES_START}\n{build_stats_badges(USERNAME, followers, total_stars)}\n{BADGES_END}"
        badges_re = re.compile(re.escape(BADGES_START) + r".*?" + re.escape(BADGES_END), re.DOTALL)
        updated = badges_re.sub(badges_block, updated, count=1)

    if updated != content:
        README_PATH.write_text(updated, encoding="utf-8")
        print(f"Updated README.md with {len(repos)} repositories.")
    else:
        print(f"README.md already up to date ({len(repos)} repositories).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
