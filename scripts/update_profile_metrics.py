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


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def format_count(value: int) -> str:
    return f"{value:,}"


def render_telemetry(metrics: dict[str, object], updated_at: str) -> str:
    cards = (
        ("PUBLIC REPOSITORIES", metrics["repositories"], "#8BE9FD"),
        ("STARS EARNED", metrics["stars"], "#C4A7FF"),
        ("FORKS", metrics["forks"], "#63F5BF"),
        ("PRIMARY LANGUAGES", metrics["languages"], "#FF9CCB"),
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
  <desc id="desc">Refreshed {esc(updated_at)} from GitHub's REST API. Shows {format_count(int(metrics['repositories']))} original public repositories, {format_count(int(metrics['stars']))} stars, {format_count(int(metrics['forks']))} forks, and {format_count(int(metrics['languages']))} primary languages.</desc>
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


def render_languages(language_counts: Counter[str], repository_count: int, updated_at: str) -> str:
    total = sum(language_counts.values())
    ranked = sorted(language_counts.items(), key=lambda item: (-item[1], item[0].casefold()))
    rows = ranked[:5]
    other_count = sum(count for _, count in ranked[5:])
    if other_count:
        rows.append((f"Other ({len(ranked) - 5} languages)", other_count))

    if not rows:
        rows = [("No language metadata", 0)]

    row_svg = []
    max_count = max((count for _, count in rows), default=0) or 1
    for index, (language, count) in enumerate(rows):
        y = 142 + index * 46
        color = LANGUAGE_COLORS[index % len(LANGUAGE_COLORS)]
        width = round(390 * count / max_count) if count else 0
        percentage = (100 * count / total) if total else 0
        row_svg.append(
            f'<text x="62" y="{y}" fill="#DCE6F2" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="14">{esc(language)}</text>'
            f'<rect x="318" y="{y - 13}" width="390" height="8" rx="4" fill="#17212E"/>'
            f'<rect x="318" y="{y - 13}" width="{width}" height="8" rx="4" fill="{color}"/>'
            f'<text x="734" y="{y}" fill="#AEBBCD" font-family="monospace" font-size="10">'
            f'{count} repos · {percentage:.1f}%</text>'
        )

    language_total = sum(language_counts.values())
    language_count = len(language_counts)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="430" viewBox="0 0 1000 430" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Language matrix from public repositories</title>
  <desc id="desc">Primary language by repository count across {format_count(repository_count)} original public repositories. {format_count(language_total)} repositories have language metadata across {language_count} languages. Refreshed {esc(updated_at)}.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1000" y2="430" gradientUnits="userSpaceOnUse"><stop stop-color="#070B12"/><stop offset=".58" stop-color="#0D1220"/><stop offset="1" stop-color="#17122A"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="#C4A7FF" stop-opacity=".2"/><stop offset="1" stop-color="#C4A7FF" stop-opacity="0"/></radialGradient>
    <style>
      @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      @keyframes trace{{to{{stroke-dashoffset:-120}}}}
      .orbit{{transform-box:view-box;transform-origin:900px 245px;animation:orbit 44s linear infinite}}
      .trace{{stroke-dasharray:8 10;animation:trace 14s linear infinite}}
      @media(prefers-reduced-motion:reduce){{.orbit,.trace{{animation:none}}}}
    </style>
  </defs>
  <rect width="1000" height="430" rx="22" fill="url(#bg)"/>
  <rect x="1" y="1" width="998" height="428" rx="21" stroke="#8BE9FD" stroke-opacity=".22"/>
  <path d="M0 58h1000" stroke="#8BE9FD" stroke-opacity=".16"/>
  <text x="36" y="37" fill="#8BE9FD" font-family="monospace" font-size="11" letter-spacing="1.8">LANGUAGE MATRIX  /  PUBLIC REPOSITORIES</text>
  <text x="962" y="37" text-anchor="end" fill="#8492A8" font-family="monospace" font-size="8">UPDATED {esc(updated_at)}</text>
  <text x="62" y="93" fill="#A8B6C8" font-family="monospace" font-size="9" letter-spacing="1">PRIMARY LANGUAGE · SHARE OF REPOSITORIES WITH LANGUAGE DATA</text>
  {''.join(row_svg)}
  <circle cx="900" cy="245" r="82" fill="url(#glow)"/>
  <circle cx="900" cy="245" r="61" stroke="#8BE9FD" stroke-opacity=".2"/>
  <circle cx="900" cy="245" r="45" stroke="#C4A7FF" stroke-opacity=".28" stroke-dasharray="3 7"/>
  <circle cx="900" cy="245" r="27" fill="#101A29" stroke="#8BE9FD" stroke-opacity=".45"/>
  <text x="900" y="242" text-anchor="middle" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" font-size="20" font-weight="700">{language_count}</text>
  <text x="900" y="260" text-anchor="middle" fill="#91A2B8" font-family="monospace" font-size="7" letter-spacing=".6">LANGUAGES</text>
  <g class="orbit"><circle cx="961" cy="245" r="4" fill="#8BE9FD"/></g>
  <path class="trace" d="M846 344h108" stroke="#C4A7FF" stroke-opacity=".65"/>
  <text x="36" y="407" fill="#718097" font-family="monospace" font-size="8" letter-spacing=".7">COUNTS ARE BY REPOSITORY PRIMARY LANGUAGE, NOT SOURCE-CODE BYTES · {format_count(repository_count)} PUBLIC REPOSITORIES</text>
</svg>"""


def write_svg(path: Path, content: str) -> None:
    ET.fromstring(content)
    path.write_text(content + "\n", encoding="utf-8")


def main() -> None:
    repositories = fetch_public_repositories()
    language_counts: Counter[str] = Counter(
        str(language)
        for repository in repositories
        if (language := repository.get("language"))
    )
    metrics = {
        "repositories": len(repositories),
        "stars": sum(int(repository.get("stargazers_count", 0)) for repository in repositories),
        "forks": sum(int(repository.get("forks_count", 0)) for repository in repositories),
        "languages": len(language_counts),
    }
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    write_svg(ROOT / "telemetry.svg", render_telemetry(metrics, updated_at))
    write_svg(
        ROOT / "language-matrix.svg",
        render_languages(language_counts, len(repositories), updated_at),
    )
    print(
        f"Updated public telemetry: {metrics['repositories']} repositories, "
        f"{metrics['stars']} stars, {metrics['forks']} forks, "
        f"{metrics['languages']} primary languages."
    )


if __name__ == "__main__":
    main()
