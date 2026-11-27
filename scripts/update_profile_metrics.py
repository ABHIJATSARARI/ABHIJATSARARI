#!/usr/bin/env python3
"""Generate profile telemetry SVGs from GitHub's public repository API."""

from __future__ import annotations

import html
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


USERNAME = "ABHIJATSARARI"
API_URL = f"https://api.github.com/users/{USERNAME}/repos"
ROOT = Path(__file__).resolve().parents[1]
PAGE_SIZE = 100
MAX_PAGES = 10
LANGUAGE_COLORS = ("#8BE9FD", "#C4A7FF", "#63F5BF", "#FF9CCB", "#FFCA72", "#6FA8FF")


def fetch_json(url: str) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{USERNAME}-profile-metrics",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API request failed ({error.code}): {detail}") from error


def fetch_public_repositories() -> list[dict[str, object]]:
    repositories: list[dict[str, object]] = []
    for page in range(1, MAX_PAGES + 1):
        url = f"{API_URL}?type=owner&per_page={PAGE_SIZE}&sort=updated&page={page}"
        result = fetch_json(url)
        if not isinstance(result, list):
            raise RuntimeError("GitHub API returned a non-list repository response")

        for repository in result:
            if not isinstance(repository, dict):
                continue
            owner = repository.get("owner")
            if (
                isinstance(owner, dict)
                and owner.get("login", "").casefold() == USERNAME.casefold()
                and not repository.get("private", False)
                and not repository.get("fork", False)
            ):
                repositories.append(repository)
        if len(result) < PAGE_SIZE:
            return repositories

    raise RuntimeError(f"Repository pagination exceeded the {MAX_PAGES}-page safety limit")


def fetch_language_data(
    repositories: list[dict[str, object]],
) -> tuple[Counter[str], Counter[str], dict[str, set[str]], int]:
    language_bytes: Counter[str] = Counter()
    language_repositories: Counter[str] = Counter()
    repositories_by_language: dict[str, set[str]] = {}
    repositories_with_language_data = 0

    for repository in repositories:
        repository_name = str(repository.get("full_name", "<unknown>"))
        languages_url = repository.get("languages_url")
        if not isinstance(languages_url, str) or not languages_url.startswith(
            "https://api.github.com/repos/"
        ):
            raise RuntimeError(f"Repository {repository_name} has no valid languages_url")

        result = fetch_json(languages_url)
        if not isinstance(result, dict):
            raise RuntimeError(f"GitHub returned invalid language data for {repository_name}")

        repository_has_language_data = False
        for language, size in result.items():
            if (
                not isinstance(language, str)
                or not isinstance(size, int)
                or isinstance(size, bool)
                or size < 0
            ):
                raise RuntimeError(
                    f"GitHub returned an invalid language byte count for {repository_name}"
                )
            if size:
                language_bytes[language] += size
                language_repositories[language] += 1
                repositories_by_language.setdefault(language, set()).add(repository_name)
                repository_has_language_data = True

        repositories_with_language_data += int(repository_has_language_data)

    return (
        language_bytes,
        language_repositories,
        repositories_by_language,
        repositories_with_language_data,
    )


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def format_count(value: int) -> str:
    return f"{value:,}"


def render_telemetry(metrics: dict[str, object], updated_at: str) -> str:
    cards = (
        ("PUBLIC REPOSITORIES", metrics["repositories"], "#8BE9FD"),
        ("STARS EARNED", metrics["stars"], "#C4A7FF"),
        ("FORKS", metrics["forks"], "#63F5BF"),
        ("LANGUAGES DETECTED", metrics["languages"], "#FF9CCB"),
    )
    card_svg = []
    for index, (label, value, color) in enumerate(cards):
        x = 258 + index * 181
        card_svg.append(
            f'<g><rect x="{x}" y="90" width="169" height="128" rx="14" '
            f'fill="#0A101A" stroke="{color}" stroke-opacity=".22"/>'
            f'<circle cx="{x + 19}" cy="116" r="3" fill="{color}"/>'
            f'<text x="{x + 31}" y="120" fill="#9BAAC0" font-family="monospace" '
            f'font-size="8" letter-spacing=".8">{esc(label)}</text>'
            f'<text x="{x + 18}" y="177" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="35" font-weight="700">{format_count(int(value))}</text>'
            f'<path d="M{x + 18} 197h132" stroke="{color}" stroke-opacity=".32"/>'
            f'</g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="280" viewBox="0 0 1000 280" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Live GitHub public repository telemetry</title>
  <desc id="desc">Refreshed {esc(updated_at)} from GitHub's REST API. Shows {format_count(int(metrics['repositories']))} original public repositories, {format_count(int(metrics['stars']))} stars, {format_count(int(metrics['forks']))} forks, and {format_count(int(metrics['languages']))} distinct languages found in repository language byte maps.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1000" y2="280" gradientUnits="userSpaceOnUse"><stop stop-color="#070B12"/><stop offset=".56" stop-color="#0D1220"/><stop offset="1" stop-color="#17122A"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="#8BE9FD" stop-opacity=".24"/><stop offset="1" stop-color="#8BE9FD" stop-opacity="0"/></radialGradient>
    <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" stroke="#B8C6D9" stroke-opacity=".045"/></pattern>
    <style>
      @keyframes pulse{{0%,100%{{opacity:.3}}50%{{opacity:.8}}}}
      @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      .pulse{{animation:pulse 5s ease-in-out infinite}}
      .orbit{{transform-box:view-box;transform-origin:129px 151px;animation:orbit 38s linear infinite}}
      @media(prefers-reduced-motion:reduce){{.pulse,.orbit{{animation:none}}}}
    </style>
  </defs>
  <rect width="1000" height="280" rx="22" fill="url(#bg)"/>
  <rect width="1000" height="280" rx="22" fill="url(#grid)"/>
  <rect x="1" y="1" width="998" height="278" rx="21" stroke="#8BE9FD" stroke-opacity=".22"/>
  <path d="M0 54h1000" stroke="#8BE9FD" stroke-opacity=".16"/>
  <text x="34" y="34" fill="#8BE9FD" font-family="monospace" font-size="11" letter-spacing="1.8">PUBLIC REPOSITORY TELEMETRY</text>
  <text x="965" y="34" text-anchor="end" fill="#94A3B8" font-family="monospace" font-size="9" letter-spacing=".6">UPDATED {esc(updated_at)}</text>
  <circle class="pulse" cx="129" cy="151" r="78" fill="url(#glow)"/>
  <circle cx="129" cy="151" r="48" stroke="#8BE9FD" stroke-opacity=".24"/>
  <circle cx="129" cy="151" r="34" stroke="#C4A7FF" stroke-opacity=".35" stroke-dasharray="2 7"/>
  <circle cx="129" cy="151" r="20" fill="#102333" stroke="#8BE9FD" stroke-opacity=".66"/>
  <path d="M119 151h20m-10-10v20" stroke="#8BE9FD" stroke-width="2"/>
  <g class="orbit"><circle cx="177" cy="151" r="3" fill="#C4A7FF"/></g>
  <text x="44" y="231" fill="#8492A8" font-family="monospace" font-size="8" letter-spacing=".8">PUBLIC DATA ONLY</text>
  {''.join(card_svg)}
  <path d="M258 244h696" stroke="#8BE9FD" stroke-opacity=".13"/>
  <text x="258" y="262" fill="#718097" font-family="monospace" font-size="8" letter-spacing=".7">ORIGINAL, NON-FORK REPOSITORIES · SOURCE: GITHUB REST API</text>
</svg>"""


def format_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    raise AssertionError("unreachable")


def render_languages(
    language_bytes: Counter[str],
    language_repositories: Counter[str],
    repositories_by_language: dict[str, set[str]],
    repository_count: int,
    repositories_with_language_data: int,
    updated_at: str,
) -> str:
    total_bytes = sum(language_bytes.values())
    ranked = sorted(language_bytes.items(), key=lambda item: (-item[1], item[0].casefold()))
    language_count = len(ranked)
    visible_languages = ranked[:7]
    top_language_names = {language for language, _ in visible_languages}
    other_bytes = sum(size for language, size in ranked if language not in top_language_names)
    other_repository_count = len(
        set().union(
            *(
                repo_names
                for language, repo_names in repositories_by_language.items()
                if language not in top_language_names
            )
        )
    )
    rows = [
        (language, size, language_repositories[language])
        for language, size in visible_languages
    ]
    if other_bytes:
        rows.append(("All other languages", other_bytes, other_repository_count))

    if not rows:
        rows = [("No language data found", 0, 0)]

    stacked_segments = []
    cumulative_x = 50.0
    stacked_width = 900.0
    for index, (language, size) in enumerate(ranked):
        segment_width = stacked_width * size / total_bytes if total_bytes else 0
        color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
        stacked_segments.append(
            f'<rect class="segment" x="{cumulative_x:.3f}" y="91" width="{segment_width:.3f}" '
            f'height="12" fill="{color}" style="animation-delay:{min(index * 45, 600)}ms"/>'
        )
        cumulative_x += segment_width

    row_svg = []
    for index, (language, size, repo_count) in enumerate(rows):
        y = 151 + index * 39
        color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
        percentage = (100 * size / total_bytes) if total_bytes else 0
        width = 250 * size / total_bytes if total_bytes else 0
        row_svg.append(
            f'<text x="54" y="{y}" fill="#DCE6F2" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="13">{esc(language)}</text>'
            f'<rect x="252" y="{y - 11}" width="250" height="7" rx="3.5" fill="#17212E"/>'
            f'<rect x="252" y="{y - 11}" width="{width:.2f}" height="7" rx="3.5" fill="{color}"/>'
            f'<text x="520" y="{y}" fill="#B8C6D9" font-family="monospace" font-size="9">'
            f'{percentage:.1f}%</text>'
            f'<text x="590" y="{y}" fill="#91A2B8" font-family="monospace" font-size="8">'
            f'{repo_count} {"repo" if repo_count == 1 else "repos"}</text>'
            f'<text x="792" y="{y}" text-anchor="end" fill="#718097" font-family="monospace" font-size="8">'
            f'{format_bytes(size)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="510" viewBox="0 0 1000 510" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Repository language fingerprint by source bytes</title>
  <desc id="desc">GitHub language byte totals across {format_count(repository_count)} original public repositories, with language percentages, repository prevalence, and byte counts. Found {language_count} distinct languages in {format_count(repositories_with_language_data)} repositories. Refreshed {esc(updated_at)}.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1000" y2="430" gradientUnits="userSpaceOnUse"><stop stop-color="#070B12"/><stop offset=".58" stop-color="#0D1220"/><stop offset="1" stop-color="#17122A"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="#C4A7FF" stop-opacity=".2"/><stop offset="1" stop-color="#C4A7FF" stop-opacity="0"/></radialGradient>
    <style>
      @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      @keyframes sweep{{to{{stroke-dashoffset:-160}}}}
      @keyframes appear{{from{{opacity:.3;transform:scaleX(0)}}to{{opacity:1;transform:scaleX(1)}}}}
      @keyframes breathe{{0%,100%{{opacity:.25}}50%{{opacity:.7}}}}
      .orbit{{transform-box:view-box;transform-origin:892px 286px;animation:orbit 48s linear infinite}}
      .segment{{transform-box:fill-box;transform-origin:left;animation:appear 1.2s cubic-bezier(.2,.8,.2,1) both}}
      .sweep{{stroke-dasharray:5 8;animation:sweep 18s linear infinite}}
      .glow{{animation:breathe 6s ease-in-out infinite}}
      @media(prefers-reduced-motion:reduce){{.orbit,.segment,.sweep,.glow{{animation:none}}}}
    </style>
  </defs>
  <rect width="1000" height="510" rx="22" fill="url(#bg)"/>
  <rect x="1" y="1" width="998" height="508" rx="21" stroke="#8BE9FD" stroke-opacity=".22"/>
  <path d="M0 59h1000" stroke="#8BE9FD" stroke-opacity=".16"/>
  <text x="36" y="37" fill="#8BE9FD" font-family="monospace" font-size="11" letter-spacing="1.8">LANGUAGE FINGERPRINT  /  CODE COMPOSITION</text>
  <text x="962" y="37" text-anchor="end" fill="#8492A8" font-family="monospace" font-size="8">UPDATED {esc(updated_at)}</text>
  <text x="51" y="80" fill="#A8B6C8" font-family="monospace" font-size="8" letter-spacing=".8">BYTE SHARE ACROSS ALL REPOSITORIES</text>
  {''.join(stacked_segments)}
  <path d="M50 119h900" stroke="#8BE9FD" stroke-opacity=".1"/>
  <text x="54" y="135" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".7">LANGUAGE</text>
  <text x="252" y="135" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".7">DISTRIBUTION</text>
  <text x="520" y="135" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".7">BYTE SHARE</text>
  <text x="590" y="135" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".7">REPOSITORIES</text>
  <text x="792" y="135" text-anchor="end" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".7">SOURCE BYTES</text>
  {''.join(row_svg)}
  <circle class="glow" cx="892" cy="326" r="72" fill="url(#glow)"/>
  <circle cx="892" cy="326" r="56" stroke="#8BE9FD" stroke-opacity=".18"/>
  <circle cx="892" cy="326" r="40" stroke="#C4A7FF" stroke-opacity=".3" stroke-dasharray="3 7"/>
  <circle cx="892" cy="326" r="25" fill="#101A29" stroke="#8BE9FD" stroke-opacity=".45"/>
  <text x="892" y="323" text-anchor="middle" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" font-size="15" font-weight="700">{language_count}</text>
  <text x="892" y="339" text-anchor="middle" fill="#91A2B8" font-family="monospace" font-size="6" letter-spacing=".5">LANGS</text>
  <g class="orbit"><circle cx="948" cy="326" r="4" fill="#8BE9FD"/></g>
  <path class="sweep" d="M841 390h102" stroke="#C4A7FF" stroke-opacity=".7"/>
  <text x="36" y="477" fill="#718097" font-family="monospace" font-size="8" letter-spacing=".6">LANGUAGE BYTES ARE GITHUB'S CODE-COMPOSITION ESTIMATE · {format_count(repositories_with_language_data)} OF {format_count(repository_count)} REPOSITORIES CONTAIN DETECTED CODE</text>
</svg>"""


def write_svg(path: Path, content: str) -> None:
    ET.fromstring(content)
    path.write_text(content + "\n", encoding="utf-8")


def main() -> None:
    repositories = fetch_public_repositories()
    (
        language_bytes,
        language_repositories,
        repositories_by_language,
        repositories_with_language_data,
    ) = fetch_language_data(repositories)
    metrics = {
        "repositories": len(repositories),
        "stars": sum(int(repository.get("stargazers_count", 0)) for repository in repositories),
        "forks": sum(int(repository.get("forks_count", 0)) for repository in repositories),
        "languages": len(language_bytes),
    }
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d UTC")

    write_svg(ROOT / "telemetry.svg", render_telemetry(metrics, updated_at))
    write_svg(
        ROOT / "language-matrix.svg",
        render_languages(
            language_bytes,
            language_repositories,
            repositories_by_language,
            len(repositories),
            repositories_with_language_data,
            updated_at,
        ),
    )
    print(
        f"Updated public telemetry: {metrics['repositories']} repositories, "
        f"{metrics['stars']} stars, {metrics['forks']} forks, "
        f"{metrics['languages']} distinct languages in repository language byte maps."
    )


if __name__ == "__main__":
    main()
