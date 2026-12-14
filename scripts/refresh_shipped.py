#!/usr/bin/env python3
"""Refresh the bounded 'Just shipped' section from public default branches."""
import argparse
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

OWNER = "ashermenachem"
PROJECTS = {
    "afterglow": "Afterglow", "LensCue": "LensCue", "deepframe": "Deepframe",
    "Glimpse": "Glimpse", "asher-portal": "Asher Portal",
    "asher-terminal": "Asher Terminal", "photo-forensics": "Photo Forensics",
}
START = "<!-- just-shipped:start -->"
END = "<!-- just-shipped:end -->"
NOISE = re.compile(r"^(merge\b|(?:docs|chore|ci|style|test|build)\b|refresh (just shipped|readme)|docs?-only|update readme|bump\b)", re.I)
SPECIAL = re.compile(r"[^\w\s.,!?;:'’“”&/+=-]", re.UNICODE)

def safe_title(message):
    subject = message.splitlines()[0] if message.splitlines() else ""
    subject = "".join(c for c in subject if unicodedata.category(c)[0] != "C")
    subject = re.sub(r"^(feat|fix|perf|refactor)(\([^)]+\))?!?:\s*", "", subject, flags=re.I)
    title = " ".join(SPECIAL.sub(" ", subject).split()).strip()
    title = (title[:105].rsplit(" ", 1)[0] + "…") if len(title) > 105 else title
    return title.replace("&", "&amp;")

def select_commits(batches, limit=4):
    out = []
    for repo, label in PROJECTS.items():
        commits = batches[repo]
        if not isinstance(commits, list):
            raise ValueError(f"Expected a commit list for {repo}")
        best = []
        for row in commits:
            info = row["commit"]
            sha = row["sha"]
            raw = info["message"]
            if not re.fullmatch(r"[0-9a-f]{40}", sha) or NOISE.match(raw) or len(row.get("parents", [])) > 1:
                continue
            if any((row.get(role) or {}).get("login", "").endswith("[bot]") for role in ("author", "committer")):
                continue
            subject = safe_title(raw)
            if not subject:
                continue
            dt = datetime.fromisoformat(info["committer"]["date"].replace("Z", "+00:00"))
            if dt.tzinfo is None:
                raise ValueError(f"Commit date needs a timezone: {repo}")
            best.append((dt.astimezone(timezone.utc), label, repo, sha, subject))
        if best:
            out.append(max(best))
    return sorted(out, reverse=True)[:limit]

def render(readme, rows):
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(START) > readme.index(END):
        raise ValueError("Expected one correctly ordered marker pair")
    prefix, rest = readme.split(START, 1)
    _, suffix = rest.split(END, 1)
    lines = [f"- **{label}** · [{sha[:7]}](https://github.com/{OWNER}/{repo}/commit/{sha}) · {subject} · {dt:%b} {dt.day}, {dt.year}"
             for dt, label, repo, sha, subject in rows]
    return prefix + START + "\n" + "\n".join(lines or ["_No recent project changes to show._"]) + "\n" + END + suffix

def fetch_commits(repo):
    url = f"https://api.github.com/repos/{OWNER}/{repo}/commits?per_page=12"
    with urlopen(Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "ashermenachem-profile-refresh",
        "X-GitHub-Api-Version": "2022-11-28",
    }), timeout=15) as response:
        return json.load(response)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--readme", type=Path, default=Path("README.md"))
    p.add_argument("--fixtures", type=Path)
    args = p.parse_args()
    batches = {repo: json.loads((args.fixtures / f"{repo}.json").read_text()) if args.fixtures else fetch_commits(repo)
               for repo in PROJECTS}
    if any(not rows for rows in batches.values()):
        raise ValueError("Missing project history; leaving README unchanged")
    before = args.readme.read_text(encoding="utf-8")
    after = render(before, select_commits(batches))
    if before != after:
        args.readme.write_text(after, encoding="utf-8")

if __name__ == "__main__":
    main()
