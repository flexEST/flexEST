"""Render a GitHub profile language card using public repository statistics."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

COLORS = ("#58a6ff", "#56d364", "#f2cc60", "#f778ba", "#b392f0",
          "#ffa657", "#79c0ff", "#d2a8ff", "#8b949e")


def get(path, token):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-language-card"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request("https://api.github.com" + path, headers=headers), timeout=30) as r:
        return json.load(r)


def counts(owner, token):
    picked = []
    for page in range(1, 100):
        repos = get(f"/users/{quote(owner, safe='')}/repos?type=owner&per_page=100&page={page}", token)
        picked.extend(repo["name"] for repo in repos if not repo["private"])
        if len(repos) < 100:
            break
    def language_counts(name):
        try:
            return get(f"/repos/{quote(owner, safe='')}/{quote(name, safe='')}/languages", token)
        except HTTPError as error:
            if error.code == 403:
                details = json.load(error)
                if details.get("message") == "Repository access blocked" and details.get("block"):
                    print("Skipping a repository blocked by GitHub.", file=sys.stderr)
                    return {}
            raise
    total = Counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(language_counts, picked):
            total.update(result)
    return total


def render(total):
    selected = total.most_common(8)
    value = sum(total.values())
    other = value - sum(count for _, count in selected)
    if other:
        selected.append(("Other", other))
    height = 77 + ((len(selected) + 1) // 2) * 25
    markup = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="{height}" viewBox="0 0 480 {height}" role="img" aria-labelledby="title">',
        '<title id="title">Top languages by code size in public repositories</title>',
        f'<rect x="1" y="1" width="478" height="{height - 2}" rx="11" fill="#0d1117" stroke="#30363d"/>',
        '<text x="20" y="31" fill="#f0f6fc" font-family="sans-serif" font-size="17" font-weight="600">Top languages</text>',
        '<rect x="20" y="45" width="440" height="8" rx="4" fill="#30363d"/>',
    ]
    used = 0
    for i, (name, count) in enumerate(selected):
        previous = used
        used += count
        start = 20 + 440 * previous / value
        width = 440 * used / value + 20 - start
        x, y = 20 + 228 * (i % 2), 77 + 25 * (i // 2)
        label = escape(name)
        color = COLORS[i]
        markup += [
            f'<rect x="{start:.3f}" y="45" width="{width:.3f}" height="8" fill="{color}"/>',
            f'<circle cx="{x + 4}" cy="{y - 4}" r="4" fill="{color}"/>',
            f'<text x="{x + 15}" y="{y}" fill="#f0f6fc" font-family="sans-serif" font-size="13">{label} {100 * count / value:.1f}%</text>',
        ]
    if not selected:
        markup.append('<text x="20" y="68" fill="#8b949e" font-family="sans-serif" font-size="12">Waiting for the first refresh</text>')
    return "\n".join(markup + ["</svg>", ""])


if __name__ == "__main__":
    owner = sys.argv[1]
    if not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        raise SystemExit("Invalid GitHub username")
    result = counts(owner, os.environ.get("GH_TOKEN"))
    if not result:
        raise SystemExit("No language data returned; preserving the existing card")
    Path("languages.svg").write_text(render(result), encoding="utf-8")

