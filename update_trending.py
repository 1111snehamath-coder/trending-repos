#!/usr/bin/env python3
"""Refresh README.md with today's top GitHub Trending repositories.

Uses only the Python standard library so the GitHub Actions workflow
needs no dependency installation.
"""

import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TRENDING_URL = "https://github.com/trending?since=daily"
TOP_N = 10
README = Path(__file__).with_name("README.md")
HEADERS = {"User-Agent": "trending-repos-daily-updater"}


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def clean(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_trending(page: str) -> list[dict]:
    repos = []
    # Each trending repository is an <article class="Box-row"> block.
    for block in re.split(r'<article class="Box-row">', page)[1:]:
        name_match = re.search(
            r'<h2[^>]*>\s*<a[^>]+href="/([^"/]+/[^"/]+)"', block, re.S
        )
        if not name_match:
            continue
        name = name_match.group(1)

        desc_match = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', block, re.S)
        description = clean(desc_match.group(1)) if desc_match else ""

        lang_match = re.search(
            r'itemprop="programmingLanguage">([^<]+)<', block
        )
        language = clean(lang_match.group(1)) if lang_match else "—"

        stars_match = re.search(r"([\d,]+)\s+stars today", block)
        stars_today = stars_match.group(1) if stars_match else "—"

        repos.append(
            {
                "name": name,
                "description": description or "—",
                "language": language,
                "stars_today": stars_today,
            }
        )
        if len(repos) >= TOP_N:
            break
    return repos


def fallback_via_search_api() -> list[dict]:
    """If the Trending page layout changes, fall back to the Search API:
    recently created repositories sorted by stars."""
    since = (datetime.now(timezone.utc) - timedelta(days=14)).date().isoformat()
    url = (
        "https://api.github.com/search/repositories"
        f"?q=created:%3E{since}&sort=stars&order=desc&per_page={TOP_N}"
    )
    data = json.loads(fetch(url))
    return [
        {
            "name": item["full_name"],
            "description": item.get("description") or "—",
            "language": item.get("language") or "—",
            "stars_today": "—",
        }
        for item in data.get("items", [])
    ]


def render(repos: list[dict]) -> str:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %B %Y")
    lines = [
        "# 📈 Trending Repos",
        "",
        "The most trending repositories on GitHub, updated daily at around 9:00 AM IST.",
        "",
        f"_Last updated: {today}_",
        "",
        "| # | Repository | Description | Language | Stars today |",
        "|---|---|---|---|---|",
    ]
    for index, repo in enumerate(repos, start=1):
        description = repo["description"].replace("|", "\\|")
        lines.append(
            f"| {index} | [{repo['name']}](https://github.com/{repo['name']}) "
            f"| {description} | {repo['language']} | {repo['stars_today']} |"
        )
    lines += [
        "",
        "---",
        "",
        "_This list is refreshed automatically every day by a GitHub Actions "
        "workflow using [GitHub Trending](https://github.com/trending?since=daily)._",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    repos = []
    try:
        repos = parse_trending(fetch(TRENDING_URL))
    except Exception as error:  # noqa: BLE001 - fall back rather than fail the day
        print(f"Trending page fetch failed: {error}", file=sys.stderr)
    if len(repos) < 5:
        print("Falling back to the GitHub Search API.", file=sys.stderr)
        repos = fallback_via_search_api()
    if not repos:
        print("No repositories found; leaving README unchanged.", file=sys.stderr)
        return 1
    README.write_text(render(repos), encoding="utf-8")
    print(f"Wrote {len(repos)} trending repositories to README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
