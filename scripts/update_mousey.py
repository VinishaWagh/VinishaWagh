#!/usr/bin/env python3
"""Update Mousey's appearance from the account's last 365 days of contributions."""

import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)
SVG_PATH = Path(__file__).resolve().parents[1] / "assets" / "mousey.svg"
DEFAULT_GOAL = 1000
QUERY = """query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
      }
    }
  }
}"""


def calculate_growth(contributions, goal=DEFAULT_GOAL):
    if contributions < 0:
        raise ValueError("Contribution count cannot be negative")
    if goal <= 0:
        raise ValueError("MOUSEY_YEARLY_GOAL must be greater than zero")

    percentage = contributions / goal * 100
    visible_percentage = min(percentage, 100)
    displayed_percentage = int(visible_percentage)
    if displayed_percentage < 25:
        stage = "kitten"
    elif displayed_percentage < 60:
        stage = "teen"
    elif displayed_percentage < 100:
        stage = "grown-up"
    else:
        stage = "legendary"

    return {
        "contributions": contributions,
        "percentage": percentage,
        "visible_percentage": visible_percentage,
        "displayed_percentage": displayed_percentage,
        "per_day": contributions / 365,
        "stage": stage,
        "scale": 1 + 0.35 * visible_percentage / 100,
    }


def fetch_contributions(owner, token, start, end):
    payload = json.dumps({
        "query": QUERY,
        "variables": {
            "login": owner,
            "from": start.isoformat().replace("+00:00", "Z"),
            "to": end.isoformat().replace("+00:00", "Z"),
        },
    }).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "mousey-readme-updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)

    if data.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(data["errors"]))
    user = data.get("data", {}).get("user")
    if user is None:
        raise RuntimeError(f"GitHub user {owner!r} was not found")
    contributions = user["contributionsCollection"]["contributionCalendar"][
        "totalContributions"
    ]
    if not isinstance(contributions, int) or contributions < 0:
        raise RuntimeError("GitHub returned an invalid contribution total")
    return contributions


def _local_name(element):
    return element.tag.rsplit("}", 1)[-1]


def update_svg(path, stats, goal):
    tree = ET.parse(path)
    root = tree.getroot()
    root.set(
        "aria-label",
        "Mousey the tuxedo cat, {stage}, grown to {percentage}% from "
        "{contributions} GitHub contributions in the last 365 days.".format(
            stage=stats["stage"],
            percentage=stats["displayed_percentage"],
            contributions=stats["contributions"],
        ),
    )

    stats_label = next(
        element for element in root.iter()
        if _local_name(element) == "text"
        and element.get("x") == "28"
        and element.get("y") == "283"
    )
    stats_label.text = (
        f"Mousey, {stats['stage']} · {stats['contributions']:,} contributions · "
        f"{stats['per_day']:.2f}/day (365d)"
    )

    growth_label = next(
        element for element in root.iter()
        if _local_name(element) == "text"
        and element.get("x") == "642"
        and element.get("y") == "283"
    )
    growth_label.text = (
        f"{stats['displayed_percentage']}% grown (goal {goal:,})"
    )

    progress_bar = next(
        element for element in root.iter()
        if _local_name(element) == "rect"
        and element.get("x") == "652"
        and element.get("y") == "273"
        and element.get("fill") == "#f28aa0"
    )
    progress_bar.set("width", f"{120 * stats['visible_percentage'] / 100:.1f}")

    scene = next(
        element for element in root.iter()
        if _local_name(element) == "g" and element.get("clip-path") == "url(#panel)"
    )
    mousey = next(
        (element for element in scene if element.get("id") == "mousey-growth-scale"),
        None,
    )
    if mousey is None:
        children = list(scene)
        start = next(
            index for index, element in enumerate(children)
            if _local_name(element) == "ellipse"
            and element.get("cx") == "400"
            and element.get("cy") == "239"
            and element.get("rx") == "41.2"
        )
        end = next(
            index for index, element in enumerate(children)
            if element.get("transform") == "translate(456.5 223)"
        )
        mousey = ET.Element(
            f"{{{SVG_NAMESPACE}}}g",
            {"id": "mousey-growth-scale"},
        )
        mousey.extend(children[start:end])
        scene.insert(start, mousey)
        for element in children[start:end]:
            scene.remove(element)

    mousey.set(
        "transform",
        f"translate(400 190) scale({stats['scale']:.3f}) translate(-400 -190)",
    )
    tree.write(path, encoding="utf-8", xml_declaration=False)
    with open(path, "a", encoding="utf-8") as svg_file:
        svg_file.write("\n")


def main():
    token = os.environ.get("MOUSEY_TOKEN")
    if not token:
        raise RuntimeError("Set MOUSEY_TOKEN to authenticate with GitHub GraphQL")

    owner = os.environ.get("GITHUB_OWNER")
    if not owner:
        repository = os.environ.get("GITHUB_REPOSITORY")
        if not repository:
            raise RuntimeError("Set GITHUB_OWNER or GITHUB_REPOSITORY")
        owner = repository.split("/", 1)[0]

    goal = int(os.environ.get("MOUSEY_YEARLY_GOAL", DEFAULT_GOAL))
    end = datetime.now(timezone.utc)
    stats = calculate_growth(
        fetch_contributions(
            owner,
            token,
            end - timedelta(days=365),
            end,
        ),
        goal,
    )
    update_svg(SVG_PATH, stats, goal)
    print(
        f"Updated Mousey: {stats['contributions']} contributions, "
        f"{stats['percentage']:.1f}% grown, stage={stats['stage']}, "
        f"average={stats['per_day']:.2f}/day, scale={stats['scale']:.3f}x"
    )


if __name__ == "__main__":
    main()
