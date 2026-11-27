#!/usr/bin/env python3
"""Generate profile telemetry SVGs from GitHub's public repository API."""

from __future__ import annotations

import html
import json
import os
import re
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
PRIVATE_DESKTOP_PROJECTS = ("MacWall", "Rin Desktop Companion")
CATEGORY_DEFINITIONS = (
    {
        "title": "Applied AI",
        "description": "Agents, recommendations & practical intelligence",
        "terms": ("ai", "machine learning", "deep learning", "gemini", "vertex ai", "autonomous"),
        "languages": (),
        "featured": ("ghosted", "FarmIQ", "Synesthesia-AI"),
        "private": (),
        "color": "#8BE9FD",
        "icon": '<circle cx="0" cy="0" r="3"/><circle cx="15" cy="-7" r="2.5"/><circle cx="15" cy="7" r="2.5"/><path d="m3-1 9-5M3 1l9 5" fill="none"/>',
    },
    {
        "title": "Data Science & Notebooks",
        "description": "Exploration, prediction & notebook experiments",
        "terms": ("data science", "data analysis", "data analytics", "data engineering", "prediction", "notebook", "dataset", "climate data"),
        "languages": ("jupyter notebook",),
        "featured": ("Data-Science-Project-with-Python", "Natural-Disaster-Prediction-in-R", "data_engineering"),
        "private": (),
        "color": "#C4A7FF",
        "icon": '<path d="M-9 8V-3h4V8m3 0v-8h4v8m3 0V-8h4V8" fill="none"/>',
    },
    {
        "title": "Mobile Apps",
        "description": "Android apps & mobile-first experiences",
        "terms": ("android", "mobile app", "mobile application", "ios", "whatsapp"),
        "languages": (),
        "featured": ("Synesthesia-AI", "Clima-AI", "FarmIQ"),
        "private": (),
        "color": "#63F5BF",
        "icon": '<rect x="-7" y="-11" width="14" height="22" rx="3" fill="none"/><path d="M-2 7h4" fill="none"/>',
    },
    {
        "title": "Desktop Software",
        "description": "Native desktop tools & desktop companions",
        "terms": ("desktop", "macos", "mac os", "native mac", "menu bar"),
        "languages": (),
        "featured": (),
        "private": PRIVATE_DESKTOP_PROJECTS,
        "color": "#FF9CCB",
        "icon": '<rect x="-10" y="-8" width="20" height="14" rx="2" fill="none"/><path d="M-5 10h10m-5-4v4" fill="none"/>',
    },
    {
        "title": "Web Applications",
        "description": "Web products, platforms & dashboards",
        "terms": ("web app", "web application", "web based", "web/app", "website", "platform", "dashboard", "next.js", "websocket"),
        "languages": (),
        "featured": ("ghosted", "resisync", "neurobridge", "Grimoire--The-Contextual-OS"),
        "private": (),
        "color": "#FFCA72",
        "icon": '<rect x="-10" y="-8" width="20" height="16" rx="2" fill="none"/><path d="M-10-3h20m-15-2h1m3 0h1" fill="none"/>',
    },
    {
        "title": "Interactive Web",
        "description": "Visualizers, simulations & playful interfaces",
        "terms": ("interactive", "playground", "visualizer", "visualization", "simulation", "timeline", "real time", "realtime", "game", "puzzle", "visual", "cinematic experience"),
        "languages": (),
        "featured": ("FIBO-Parameter-Visualizer", "SynthCity", "404-City", "chronos", "code-to-documentary"),
        "private": (),
        "color": "#6FA8FF",
        "icon": '<path d="M-10 5 0-7l10 12M-10 5h20" fill="none"/><circle cx="-10" cy="5" r="2"/><circle cy="-7" r="2"/><circle cx="10" cy="5" r="2"/>',
    },
)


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


def fetch_account_profile() -> dict[str, object]:
    result = fetch_json(f"https://api.github.com/users/{USERNAME}")
    if not isinstance(result, dict):
        raise RuntimeError("GitHub returned invalid account profile data")
    if not isinstance(result.get("name"), str) or not isinstance(result.get("created_at"), str):
        raise RuntimeError("GitHub account profile is missing a display name or creation date")
    for field in ("public_repos", "followers"):
        if not isinstance(result.get(field), int) or isinstance(result.get(field), bool):
            raise RuntimeError(f"GitHub account profile is missing a valid {field} count")
    return result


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


def render_header(
    profile: dict[str, object],
    metrics: dict[str, object],
) -> str:
    display_name = str(profile["name"])
    joined = datetime.fromisoformat(str(profile["created_at"]).replace("Z", "+00:00"))
    joined_label = joined.strftime("%b %Y").upper()
    cards = (
        ("PUBLIC REPOS", profile["public_repos"], "#8BE9FD"),
        ("FOLLOWERS", profile["followers"], "#C4A7FF"),
        ("STARS EARNED", metrics["stars"], "#63F5BF"),
        ("CODE LANGUAGES", metrics["languages"], "#FF9CCB"),
    )
    stats_svg = []
    for index, (label, value, color) in enumerate(cards):
        x = 64 + index * 160
        stats_svg.append(
            f'<g class="statCard" style="animation-delay:-{index * 0.8:.1f}s">'
            f'<rect x="{x}" y="346" width="148" height="48" rx="10" '
            f'fill="#0A101A" fill-opacity=".92" stroke="{color}" stroke-opacity=".23"/>'
            f'<circle cx="{x + 14}" cy="362" r="2.5" fill="{color}"/>'
            f'<text x="{x + 23}" y="365" fill="#91A2B8" font-family="monospace" '
            f'font-size="7" letter-spacing=".6">{esc(label)}</text>'
            f'<text x="{x + 14}" y="385" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="17" font-weight="700">{format_count(int(value))}</text></g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="420" viewBox="0 0 1100 420" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">{esc(display_name)} — GitHub profile in orbit</title>
  <desc id="desc">The GitHub profile of {esc(display_name)}, @{esc(USERNAME)}. Member since {esc(joined_label)}. The public account has {format_count(int(profile['public_repos']))} repositories and {format_count(int(profile['followers']))} followers, with {format_count(int(metrics['languages']))} detected code languages across original public projects.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1100" y2="420" gradientUnits="userSpaceOnUse"><stop stop-color="#05070B"/><stop offset=".58" stop-color="#0A0E19"/><stop offset="1" stop-color="#16112A"/></linearGradient>
    <linearGradient id="planet" x1="788" y1="83" x2="998" y2="294" gradientUnits="userSpaceOnUse"><stop stop-color="#DBFCFF"/><stop offset=".3" stop-color="#66DCF4"/><stop offset=".68" stop-color="#786BFF"/><stop offset="1" stop-color="#C15AFF"/></linearGradient>
    <linearGradient id="orbit" x1="688" y1="209" x2="1070" y2="209" gradientUnits="userSpaceOnUse"><stop stop-color="#8BE9FD" stop-opacity="0"/><stop offset=".38" stop-color="#8BE9FD"/><stop offset=".72" stop-color="#C4A7FF"/><stop offset="1" stop-color="#C4A7FF" stop-opacity="0"/></linearGradient>
    <radialGradient id="nebula" cx="0" cy="0" r="1" gradientTransform="matrix(0 220 -310 0 888 206)" gradientUnits="userSpaceOnUse"><stop stop-color="#7653FF" stop-opacity=".2"/><stop offset="1" stop-color="#7653FF" stop-opacity="0"/></radialGradient>
    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" stroke="#A8B9D2" stroke-opacity=".045"/></pattern>
    <style>
      @keyframes twinkle{{0%,100%{{opacity:.3}}50%{{opacity:.9}}}}
      @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      @keyframes drift{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-3px)}}}}
      .star{{animation:twinkle 5.5s ease-in-out infinite}}
      .orbit{{transform-box:view-box;transform-origin:890px 210px;animation:orbit 100s linear infinite}}
      .statCard{{animation:drift 7s ease-in-out infinite}}
      @media(prefers-reduced-motion:reduce){{.star,.orbit,.statCard{{animation:none}}}}
    </style>
  </defs>
  <rect width="1100" height="420" rx="24" fill="url(#bg)"/><rect width="1100" height="420" rx="24" fill="url(#grid)"/><rect width="1100" height="420" rx="24" fill="url(#nebula)"/><rect x="1" y="1" width="1098" height="418" rx="23" stroke="#8BE9FD" stroke-opacity=".2"/>
  <path d="M24 70V24h46M1030 24h46v46M24 350v46h46m960 0h46v-46" stroke="#8BE9FD" stroke-opacity=".4"/>
  <g fill="#EAFBFF"><circle class="star" cx="76" cy="58" r="1.5"/><circle cx="157" cy="296" r="1.2" opacity=".55"/><circle class="star" cx="292" cy="72" r="1.4" style="animation-delay:1.6s"/><circle cx="418" cy="270" r="1.5" opacity=".58"/><circle class="star" cx="534" cy="52" r="1.2" style="animation-delay:2.4s"/><circle cx="638" cy="109" r="1.1" opacity=".6"/><circle class="star" cx="711" cy="51" r="1.5" style="animation-delay:1s"/><circle cx="1033" cy="62" r="1.5" opacity=".78"/><circle class="star" cx="1050" cy="311" r="1.3" style="animation-delay:3s"/><circle cx="986" cy="365" r="1.1" opacity=".6"/><circle cx="350" cy="363" r="1.3" opacity=".5"/></g>
  <g stroke="#8BE9FD" stroke-opacity=".2"><path d="m638 109 73-58 91 33M76 58l81 29 135-15"/><path d="M46 337h110m852 50h58" stroke-dasharray="2 7"/></g>
  <g fill="#8BE9FD"><circle cx="638" cy="109" r="2"/><circle cx="711" cy="51" r="2"/><circle cx="802" cy="84" r="2"/><circle cx="76" cy="58" r="2"/><circle cx="157" cy="87" r="2"/><circle cx="292" cy="72" r="2"/></g>
  <circle cx="890" cy="210" r="144" fill="#7758FF" fill-opacity=".09"/>
  <circle cx="890" cy="210" r="104" fill="url(#planet)"/>
  <path d="M786 200c23-51 76-88 134-94 35 25 62 63 71 106-48 59-122 89-198 74-8-27-10-58-7-86Z" fill="#080A13" fill-opacity=".27"/>
  <path d="M802 160c28 17 56 26 90 27 37 1 69-9 98-26M800 244c33-19 65-29 102-28 33 1 61 9 88 26" stroke="#EAFBFF" stroke-opacity=".16"/>
  <g class="orbit"><ellipse cx="890" cy="210" rx="198" ry="54" transform="rotate(-17 890 210)" stroke="url(#orbit)" stroke-width="2"/><ellipse cx="890" cy="210" rx="222" ry="76" transform="rotate(-17 890 210)" stroke="#C4A7FF" stroke-opacity=".19"/></g>
  <circle cx="1074" cy="158" r="4" fill="#8BE9FD"/><circle cx="710" cy="267" r="3" fill="#C4A7FF"/>
  <path d="M62 88v32m-16-16h32" stroke="#8BE9FD" stroke-width="1.5" stroke-opacity=".8"/>
  <text x="64" y="129" fill="#8BE9FD" font-family="monospace" font-size="12" letter-spacing="2">GITHUB PROFILE  /  @{esc(USERNAME)}</text>
  <text x="60" y="190" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" font-size="48" font-weight="700" letter-spacing="-1.5">{esc(display_name)}</text>
  <text x="64" y="224" fill="#8BE9FD" font-family="monospace" font-size="12" letter-spacing="1.5">IDEAS INTO ORBIT.</text>
  <text x="64" y="255" fill="#D3D9E8" font-family="Arial,Helvetica,sans-serif" font-size="17">Designing thoughtful software for a more interesting world.</text>
  <text x="64" y="289" fill="#9DA9BD" font-family="monospace" font-size="10" letter-spacing=".9">DESKTOP EXPERIENCES  ·  INTERACTIVE SYSTEMS  ·  APPLIED AI</text>
  <g class="profileStats">{''.join(stats_svg)}</g>
  <text x="64" y="412" fill="#8E9BB2" font-family="monospace" font-size="8" letter-spacing="1">MEMBER SINCE {esc(joined_label)}  ·  {format_count(int(metrics['repositories']))} ORIGINAL PUBLIC BUILDS  ·  PROFILE DATA FROM GITHUB</text>
</svg>"""


def classify_project_categories(
    repositories: list[dict[str, object]],
) -> list[dict[str, object]]:
    categories = []
    for definition in CATEGORY_DEFINITIONS:
        terms = tuple(str(term) for term in definition["terms"])
        accepted_languages = {
            str(language).casefold() for language in definition["languages"]
        }
        matches = []
        for repository in repositories:
            name = str(repository.get("name", ""))
            topics = repository.get("topics", [])
            if not isinstance(topics, list):
                topics = []
            searchable = " ".join(
                [
                    name,
                    str(repository.get("description") or ""),
                    str(repository.get("language") or ""),
                    *(str(topic) for topic in topics),
                ]
            )
            normalized = f" {re.sub(r'[^a-z0-9+]+', ' ', searchable.casefold()).strip()} "
            has_language_match = str(repository.get("language") or "").casefold() in accepted_languages
            has_term_match = any(
                f" {re.sub(r'[^a-z0-9+]+', ' ', term.casefold()).strip()} " in normalized
                for term in terms
            )
            if has_language_match or has_term_match:
                matches.append(repository)

        by_name = {str(repo.get("name", "")).casefold(): repo for repo in matches}
        ordered_matches = [
            by_name[name.casefold()]
            for name in definition["featured"]
            if name.casefold() in by_name
        ]
        ordered_names = {str(repo.get("name", "")).casefold() for repo in ordered_matches}
        ordered_matches.extend(
            sorted(
                (
                    repo for repo in matches
                    if str(repo.get("name", "")).casefold() not in ordered_names
                ),
                key=lambda repo: (
                    -int(repo.get("stargazers_count", 0)),
                    str(repo.get("name", "")).casefold(),
                ),
            )
        )
        private_projects = list(definition["private"])
        categories.append(
            {
                **definition,
                "public_projects": ordered_matches,
                "private_projects": private_projects,
                "count": len(ordered_matches) + len(private_projects),
            }
        )
    return categories


def display_project_name(repository: dict[str, object]) -> str:
    name = str(repository.get("name", ""))
    known_names = {
        "ghosted": "Ghosted",
        "farmiq": "FarmIQ",
        "synesthesia-ai": "Synesthesia AI",
        "data-science-project-with-python": "Data Science Project",
        "natural-disaster-prediction-in-r": "Disaster Prediction",
        "data_engineering": "Data Engineering",
        "clima-ai": "Clima AI",
        "resisync": "ResiSync",
        "neurobridge": "Neurobridge",
        "grimoire--the-contextual-os": "Grimoire",
        "fibo-parameter-visualizer": "FIBO Visualizer",
        "synthcity": "SynthCity",
        "404-city": "404 City",
        "chronos": "Chronos",
        "code-to-documentary": "Code to Documentary",
    }
    return known_names.get(name.casefold(), re.sub(r"[-_]+", " ", name).strip())


def render_systems(
    repositories: list[dict[str, object]],
    updated_at: str,
) -> str:
    categories = classify_project_categories(repositories)
    maximum_count = max((int(category["count"]) for category in categories), default=1) or 1
    category_svg = []
    for index, category in enumerate(categories):
        column = index % 3
        row = index // 3
        x = 38 + column * 308
        y = 116 + row * 154
        color = str(category["color"])
        count = int(category["count"])
        count_label = f"{count} {'BUILD' if count == 1 else 'BUILDS'}"
        private_count = len(category["private_projects"])
        if private_count:
            count_label += f" · {private_count} PRIVATE"

        examples = [
            display_project_name(project)
            for project in category["public_projects"][:2]
        ]
        examples.extend(category["private_projects"][: 2 - len(examples)])
        example_label = "  ·  ".join(examples) if examples else "More projects in the public profile"
        bar_width = 248 * count / maximum_count
        icon = str(category["icon"])
        category_svg.append(
            f'<g class="category" style="animation-delay:-{(index % 6) * 0.65:.2f}s">'
            f'<rect x="{x}" y="{y}" width="292" height="136" rx="15" fill="#0A101A" '
            f'stroke="{color}" stroke-opacity=".24"/>'
            f'<circle class="halo" cx="{x + 25}" cy="{y + 26}" r="18" fill="{color}" fill-opacity=".08"/>'
            f'<g transform="translate({x + 25} {y + 26})" stroke="{color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round" fill="{color}">{icon}</g>'
            f'<text x="{x + 50}" y="{y + 25}" fill="#EAF2FC" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="13" font-weight="700">{esc(category["title"])}</text>'
            f'<text x="{x + 50}" y="{y + 43}" fill="{color}" font-family="monospace" '
            f'font-size="8" letter-spacing=".5">{esc(count_label)}</text>'
            f'<text x="{x + 18}" y="{y + 68}" fill="#AEBBCD" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="10">{esc(category["description"])}</text>'
            f'<rect x="{x + 18}" y="{y + 80}" width="248" height="3" rx="1.5" fill="#17212E"/>'
            f'<rect class="meter" x="{x + 18}" y="{y + 80}" width="{bar_width:.2f}" height="3" '
            f'rx="1.5" fill="{color}"/>'
            f'<text x="{x + 18}" y="{y + 101}" fill="#718097" font-family="monospace" '
            f'font-size="7" letter-spacing=".5">SELECTED BUILDS</text>'
            f'<text x="{x + 18}" y="{y + 119}" fill="#D2DCE8" font-family="Arial,Helvetica,sans-serif" '
            f'font-size="9">{esc(example_label)}</text></g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="460" viewBox="0 0 1000 460" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Technology constellation — project domains from {esc(USERNAME)}'s repositories</title>
  <desc id="desc">Six overlapping project categories derived from repository descriptions, topics, and project metadata: Applied AI, Data Science and Notebooks, Mobile Apps, Desktop Software, Web Applications, and Interactive Web. Counts include two known private desktop builds. Data refreshed {esc(updated_at)}.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1000" y2="460" gradientUnits="userSpaceOnUse"><stop stop-color="#070B12"/><stop offset=".58" stop-color="#0D1220"/><stop offset="1" stop-color="#17122A"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="#8BE9FD" stop-opacity=".2"/><stop offset="1" stop-color="#8BE9FD" stop-opacity="0"/></radialGradient>
    <style>
      @keyframes orbit{{to{{transform:rotate(360deg)}}}}
      @keyframes float{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-2px)}}}}
      @keyframes pulse{{0%,100%{{opacity:.3}}50%{{opacity:.8}}}}
      @keyframes grow{{from{{transform:scaleX(0);opacity:.5}}to{{transform:scaleX(1);opacity:1}}}}
      .orbit{{transform-box:view-box;transform-origin:930px 77px;animation:orbit 48s linear infinite}}
      .category{{transform-box:view-box;animation:float 7s ease-in-out infinite}}
      .halo{{animation:pulse 5s ease-in-out infinite}}
      .meter{{transform-box:fill-box;transform-origin:left;animation:grow 1.4s cubic-bezier(.2,.8,.2,1) both}}
      @media(prefers-reduced-motion:reduce){{.orbit,.category,.halo,.meter{{animation:none}}}}
    </style>
  </defs>
  <rect width="1000" height="460" rx="22" fill="url(#bg)"/>
  <rect x="1" y="1" width="998" height="458" rx="21" stroke="#8BE9FD" stroke-opacity=".22"/>
  <path d="M0 56h1000" stroke="#8BE9FD" stroke-opacity=".16"/>
  <text x="36" y="35" fill="#8BE9FD" font-family="monospace" font-size="11" letter-spacing="1.6">TECHNOLOGY CONSTELLATION  /  @{esc(USERNAME)}</text>
  <text x="965" y="35" text-anchor="end" fill="#94A3B8" font-family="monospace" font-size="8" letter-spacing=".7">{format_count(len(repositories))} PUBLIC REPOSITORIES</text>
  <text x="40" y="84" fill="#F0F5FC" font-family="Arial,Helvetica,sans-serif" font-size="19" font-weight="700">Six domains. One curious builder.</text>
  <text x="40" y="101" fill="#8291A7" font-family="monospace" font-size="8" letter-spacing=".65">PROJECT CATEGORIES · SOME BUILDS BELONG TO MORE THAN ONE DOMAIN</text>
  <circle cx="930" cy="78" r="34" fill="url(#glow)"/>
  <circle cx="930" cy="78" r="22" stroke="#8BE9FD" stroke-opacity=".2"/>
  <circle cx="930" cy="78" r="14" fill="#101A29" stroke="#C4A7FF" stroke-opacity=".45"/>
  <text x="930" y="81" text-anchor="middle" fill="#F4F7FF" font-family="Arial,Helvetica,sans-serif" font-size="11" font-weight="700">06</text>
  <g class="orbit"><circle cx="952" cy="78" r="2.5" fill="#8BE9FD"/></g>
  {''.join(category_svg)}
  <path d="M40 437h920" stroke="#8BE9FD" stroke-opacity=".14"/>
  <text x="40" y="452" fill="#718097" font-family="monospace" font-size="8" letter-spacing=".6">CLASSIFIED FROM REPOSITORY DESCRIPTIONS, TOPICS &amp; PROJECT SIGNALS · INCLUDES 2 OWNER-ACCESS DESKTOP BUILDS</text>
</svg>"""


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
    profile = fetch_account_profile()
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
    write_svg(ROOT / "header.svg", render_header(profile, metrics))
    write_svg(
        ROOT / "systems.svg",
        render_systems(repositories, updated_at),
    )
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
