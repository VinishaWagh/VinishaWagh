#!/usr/bin/env python3
"""Update Mousey's size and status from the account's last 365 days of GitHub contributions."""
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOKEN = os.environ["MOUSEY_TOKEN"]
OWNER = os.environ.get("GITHUB_OWNER") or os.environ["GITHUB_REPOSITORY"].split("/")[0]
SVG_PATH = Path("assets/mousey.svg")
GOAL = int(os.environ.get("MOUSEY_YEARLY_GOAL", "1000"))

end = datetime.now(timezone.utc)
start = end - timedelta(days=365)
query = """query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalContributions
    }
  }
}"""
payload = json.dumps({"query": query, "variables": {
    "login": OWNER,
    "from": start.isoformat().replace("+00:00", "Z"),
    "to": end.isoformat().replace("+00:00", "Z"),
}}).encode()
request = urllib.request.Request(
    "https://api.github.com/graphql", data=payload,
    headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
               "User-Agent": "mousey-readme-updater"}, method="POST")
with urllib.request.urlopen(request, timeout=30) as response:
    data = json.load(response)
if data.get("errors"):
    raise RuntimeError("GitHub GraphQL error: " + json.dumps(data["errors"]))
contributions = data["data"]["user"]["contributionsCollection"]["totalContributions"]

progress = min(100.0, contributions / max(GOAL, 1) * 100)
# Mousey grows continuously from 1.0x to 1.65x as the yearly goal is reached.
scale = 1.0 + 0.65 * progress / 100
if progress < 25:
    stage = "kitten"
elif progress < 60:
    stage = "teen"
elif progress < 100:
    stage = "grown-up"
else:
    stage = "legendary"
per_day = contributions / 365

svg = SVG_PATH.read_text(encoding="utf-8")
svg = svg.replace(
    'aria-label="Mousey the tuxedo cat as a kitten, playing with yarn, sized by 1.9 commits a day over the last 100 days."',
    f'aria-label="Mousey the tuxedo cat, {stage}, grown to {progress:.0f} percent from {contributions} GitHub contributions in the last 365 days."')
svg = re.sub(r'Mousey, kitten · [^<]*',
             f'Mousey, {stage} · {contributions:,} contributions in the last 365 days', svg)
svg = re.sub(r'>2% grown</text>', f'>{progress:.0f}% grown</text>', svg)
svg = re.sub(r'<rect x="652" y="273" width="120" height="11" rx="5.5" fill="#f3d2b8"/><rect x="652" y="273" width="[0-9.]+" height="11" rx="5.5" fill="#f28aa0"/>',
             f'<rect x="652" y="273" width="120" height="11" rx="5.5" fill="#f3d2b8"/><rect x="652" y="273" width="{120 * progress / 100:.1f}" height="11" rx="5.5" fill="#f28aa0"/>', svg)
# Scale the cat (including its shadow and playful effects) around its center.
start_marker = '<ellipse cx="400" cy="239" rx="41.2"'
end_marker = '<g transform="translate(456.5 223)">'
if start_marker in svg and end_marker in svg and 'mousey-growth-scale' not in svg:
    svg = svg.replace(start_marker,
        f'<g id="mousey-growth-scale" transform="translate(400 190) scale({scale:.3f}) translate(-400 -190)">{start_marker}', 1)
    svg = svg.replace(end_marker, '</g>' + end_marker, 1)

SVG_PATH.write_text(svg + "\n", encoding="utf-8")
print(f"Updated Mousey: {contributions} contributions, {progress:.1f}% grown, stage={stage}, scale={scale:.3f}x")
