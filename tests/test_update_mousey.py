import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from scripts.update_mousey import calculate_growth, fetch_contributions, update_svg


SVG_PATH = Path(__file__).resolve().parents[1] / "assets" / "mousey.svg"
SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"


class GrowthTests(unittest.TestCase):
    def test_growth_stages_and_visual_cap(self):
        cases = [
            (0, "kitten", 0),
            (249, "kitten", 24),
            (250, "teen", 25),
            (599, "teen", 59),
            (600, "grown-up", 60),
            (999, "grown-up", 99),
            (1000, "legendary", 100),
            (1200, "legendary", 100),
        ]
        for contributions, expected_stage, expected_display in cases:
            with self.subTest(contributions=contributions):
                stats = calculate_growth(contributions)
                self.assertEqual(stats["stage"], expected_stage)
                self.assertEqual(stats["displayed_percentage"], expected_display)
                self.assertEqual(stats["contributions"], contributions)
                self.assertEqual(stats["per_day"], contributions / 365)
                self.assertLessEqual(stats["visible_percentage"], 100)

    def test_goal_must_be_positive(self):
        with self.assertRaises(ValueError):
            calculate_growth(10, goal=0)

    def test_fetches_total_from_contribution_calendar(self):
        response = io.BytesIO(json.dumps({
            "data": {
                "user": {
                    "contributionsCollection": {
                        "contributionCalendar": {"totalContributions": 321}
                    }
                }
            }
        }).encode())
        start = "2026-01-01T00:00:00Z"
        end = "2027-01-01T00:00:00Z"
        with patch(
            "scripts.update_mousey.urllib.request.urlopen",
            return_value=response,
        ) as urlopen:
            total = fetch_contributions(
                "VinishaWagh",
                "test-token",
                datetime.fromisoformat(start.replace("Z", "+00:00")),
                datetime.fromisoformat(end.replace("Z", "+00:00")),
            )

        self.assertEqual(total, 321)
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertIn("contributionCalendar", payload["query"])
        self.assertEqual(payload["variables"]["login"], "VinishaWagh")

    def test_svg_updates_statistics_and_preserves_animations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mousey.svg"
            path.write_bytes(SVG_PATH.read_bytes())
            original = ET.parse(path).getroot()
            original_animations = len(list(original.iter(f"{SVG_NAMESPACE}animate")))
            original_animations += len(list(original.iter(f"{SVG_NAMESPACE}animateTransform")))

            stats = calculate_growth(1500)
            update_svg(path, stats, goal=1000)

            root = ET.parse(path).getroot()
            stats_label = next(
                node for node in root.iter(f"{SVG_NAMESPACE}text")
                if node.get("x") == "28" and node.get("y") == "283"
            )
            growth_label = next(
                node for node in root.iter(f"{SVG_NAMESPACE}text")
                if node.get("x") == "642" and node.get("y") == "283"
            )
            self.assertIn("1,500 contributions", stats_label.text)
            self.assertIn("4.11/day", stats_label.text)
            self.assertEqual(growth_label.text, "100% grown (goal 1,000)")
            self.assertEqual(root.get("aria-label").count("1500"), 1)
            self.assertEqual(
                len(list(root.iter(f"{SVG_NAMESPACE}animate")))
                + len(list(root.iter(f"{SVG_NAMESPACE}animateTransform"))),
                original_animations,
            )

            bar = next(
                node for node in root.iter(f"{SVG_NAMESPACE}rect")
                if node.get("fill") == "#f28aa0"
            )
            self.assertEqual(bar.get("width"), "120.0")
            mousey = next(
                node for node in root.iter(f"{SVG_NAMESPACE}g")
                if node.get("id") == "mousey-growth-scale"
            )
            self.assertIn("scale(1.350)", mousey.get("transform"))
            first_update = path.read_bytes()
            update_svg(path, stats, goal=1000)
            self.assertEqual(path.read_bytes(), first_update)


if __name__ == "__main__":
    unittest.main()
