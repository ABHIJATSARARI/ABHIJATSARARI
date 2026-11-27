import importlib.util
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "update_profile_metrics.py"
SPEC = importlib.util.spec_from_file_location("update_profile_metrics", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
metrics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(metrics)


class FetchLanguageDataTests(unittest.TestCase):
    @patch.object(metrics, "fetch_json")
    def test_aggregates_bytes_and_repository_prevalence(self, fetch_json):
        fetch_json.side_effect = [
            {"Python": 100, "HTML": 20},
            {"Python": 50, "TypeScript": 80},
            {},
        ]
        repositories = [
            {"full_name": "ABHIJATSARARI/one", "languages_url": "https://api.github.com/repos/a/one/languages"},
            {"full_name": "ABHIJATSARARI/two", "languages_url": "https://api.github.com/repos/a/two/languages"},
            {"full_name": "ABHIJATSARARI/empty", "languages_url": "https://api.github.com/repos/a/empty/languages"},
        ]

        byte_totals, repo_counts, repos_by_language, repos_with_data = metrics.fetch_language_data(
            repositories
        )

        self.assertEqual(byte_totals, Counter({"Python": 150, "TypeScript": 80, "HTML": 20}))
        self.assertEqual(repo_counts, Counter({"Python": 2, "HTML": 1, "TypeScript": 1}))
        self.assertEqual(repos_by_language["Python"], {"ABHIJATSARARI/one", "ABHIJATSARARI/two"})
        self.assertEqual(repos_with_data, 2)


class RenderLanguageMatrixTests(unittest.TestCase):
    def test_aggregates_other_languages_without_double_counting_repositories(self):
        byte_totals = Counter({f"Language {letter}": 100 - index for index, letter in enumerate("ABCDEFG")})
        byte_totals.update({"Other one": 5, "Other two": 4})
        repo_counts = Counter({language: 1 for language in byte_totals})
        repos_by_language = {
            "Other one": {"repo-8", "repo-9"},
            "Other two": {"repo-9"},
        }

        svg = metrics.render_languages(
            byte_totals,
            repo_counts,
            repos_by_language,
            repository_count=9,
            repositories_with_language_data=9,
            updated_at="2026-11-27 UTC",
        )
        ET.fromstring(svg)

        self.assertIn("Found 9 distinct languages", svg)
        self.assertIn("All other languages", svg)
        self.assertIn("2 repos", svg)
        self.assertIn("DISTRIBUTION", svg)
        self.assertIn("BYTE SHARE", svg)
        self.assertIn("GITHUB'S CODE-COMPOSITION ESTIMATE", svg)

    def test_empty_language_data_still_renders_valid_svg(self):
        svg = metrics.render_languages(
            Counter(),
            Counter(),
            {},
            repository_count=3,
            repositories_with_language_data=0,
            updated_at="2026-11-27 UTC",
        )

        ET.fromstring(svg)
        self.assertIn("No language data found", svg)
        self.assertIn("0 distinct languages", svg)


class AccountAndConstellationTests(unittest.TestCase):
    def test_header_highlights_name_and_real_profile_fields(self):
        svg = metrics.render_header(
            {
                "name": "ABHIJAT SARARI",
                "created_at": "2020-12-05T13:57:40Z",
                "public_repos": 81,
                "followers": 1,
            },
            {"stars": 9, "languages": 24, "repositories": 56},
        )

        ET.fromstring(svg)
        self.assertIn(">ABHIJAT SARARI</text>", svg)
        self.assertIn("@ABHIJATSARARI", svg)
        self.assertIn("MEMBER SINCE DEC 2020", svg)
        self.assertIn("PUBLIC REPOS", svg)
        self.assertIn('font-size="48" font-weight="700"', svg)

    def test_constellation_groups_projects_into_overlapping_domains(self):
        repositories = [
            {
                "name": "ghosted",
                "description": "AI-driven opportunity recovery pipeline built with Next.js",
            },
            {
                "name": "Data-Science-Project-with-Python",
                "description": "",
                "language": "Jupyter Notebook",
            },
            {
                "name": "Synesthesia-AI",
                "description": "Offline Android app using Edge AI",
            },
            {
                "name": "SynthCity",
                "description": "A web-based playground for visual music",
            },
            {
                "name": "FIBO-Parameter-Visualizer",
                "description": "Real-time interactive visualizer",
            },
        ]
        categories = {
            str(category["title"]): int(category["count"])
            for category in metrics.classify_project_categories(repositories)
        }
        svg = metrics.render_systems(repositories, "2026-11-27 UTC")
        root = ET.fromstring(svg)
        cards = root.findall(".//{http://www.w3.org/2000/svg}g[@class='category']")
        self.assertEqual(len(cards), 6)
        self.assertEqual(
            categories,
            {
                "Applied AI": 2,
                "Data Science & Notebooks": 1,
                "Mobile Apps": 1,
                "Desktop Software": 2,
                "Web Applications": 2,
                "Interactive Web": 2,
            },
        )
        self.assertIn("Applied AI", svg)
        self.assertIn("Data Science &amp; Notebooks", svg)
        self.assertIn("Mobile Apps", svg)
        self.assertIn("Desktop Software", svg)
        self.assertIn("Web Applications", svg)
        self.assertIn("Interactive Web", svg)
        self.assertIn("MacWall  ·  Rin Desktop Companion", svg)
        self.assertIn("PROJECT CATEGORIES", svg)


if __name__ == "__main__":
    unittest.main()
