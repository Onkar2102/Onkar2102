"""Collect the numbers behind the profile graphics into data/profile.json.

Uses only the standard library and git. Needs GITHUB_TOKEN for the
contribution calendar (the token GitHub Actions provides is enough).
"""
import json
import os
import subprocess
import tempfile
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LOGIN = "Onkar2102"
# Commits count as mine when the author name starts with this. It leaves out
# bots and the original authors of template repositories.
AUTHOR_PREFIX = "Onkar"
TIMEZONE = ZoneInfo("America/New_York")
SKIP_REPOS = {LOGIN}  # this profile repository
OUT = Path(__file__).resolve().parent.parent / "data" / "profile.json"

CALENDAR_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def api(path, body=None):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "User-Agent": "profile-graphics",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def contributions():
    result = api("/graphql", {"query": CALENDAR_QUERY, "variables": {"login": LOGIN}})
    if result.get("errors"):
        raise SystemExit(f"GraphQL error: {result['errors']}")
    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {
        day["date"]: day["contributionCount"]
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    }
    return calendar["totalContributions"], days


def own_repositories():
    names, page = [], 1
    while True:
        batch = api(f"/users/{LOGIN}/repos?type=owner&per_page=100&page={page}")
        names += [
            r["name"]
            for r in batch
            if not r["fork"] and not r["private"] and r["name"] not in SKIP_REPOS
        ]
        if len(batch) < 100:
            return sorted(names)
        page += 1


def commit_history(name, workdir):
    """My commits on the default branch as {sha: datetime}."""
    target = Path(workdir) / name
    subprocess.run(
        ["git", "clone", "-q", "--bare", "--filter=blob:none",
         f"https://github.com/{LOGIN}/{name}.git", str(target)],
        check=True,
    )
    head = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "-q", "--verify", "HEAD"],
        capture_output=True,
    )
    if head.returncode:  # empty repository
        return {}
    log = subprocess.run(
        ["git", "-C", str(target), "log", "--format=%H%x09%aI%x09%an"],
        check=True, capture_output=True, text=True,
    ).stdout
    commits = {}
    for line in log.splitlines():
        sha, when, author = line.split("\t", 2)
        if author.startswith(AUTHOR_PREFIX):
            commits[sha] = datetime.fromisoformat(when).astimezone(TIMEZONE)
    return commits


def summarise(total, days, histories, languages):
    """Turn raw history into the small, public summary the graphics need."""
    histories = {name: h for name, h in histories.items() if h}
    ordered = sorted(histories, key=lambda name: (min(histories[name].values()), name))

    # A repository that shares commits with an earlier-listed one grew out of it.
    # Shared commits are credited once, to the parent.
    repos, seen = [], {}
    for name in ordered:
        history = histories[name]
        shared = [sha for sha in history if sha in seen]
        own = {sha: when for sha, when in history.items() if sha not in seen}
        if not own:
            continue
        entry = {
            "name": name,
            "first": min(own.values()).date().isoformat(),
            "last": max(own.values()).date().isoformat(),
            "commits": len(own),
            "months": dict(sorted(Counter(w.strftime("%Y-%m") for w in own.values()).items())),
        }
        if shared:
            entry["parent"] = Counter(seen[sha] for sha in shared).most_common(1)[0][0]
            entry["branched"] = max(history[sha] for sha in shared).date().isoformat()
        repos.append(entry)
        seen.update({sha: name for sha in own})

    unique = {sha: when for h in histories.values() for sha, when in h.items()}
    hours = Counter(when.hour for when in unique.values())
    return {
        "updated": datetime.now(timezone.utc).date().isoformat(),
        "contributions": total,
        "days": dict(sorted(days.items())),
        "repos": repos,
        "hours": [hours.get(h, 0) for h in range(24)],
        "languages": dict(Counter(l for name in histories for l in languages[name]).most_common()),
    }


def save(summary):
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=1) + "\n")


def main():
    total, days = contributions()
    names = own_repositories()
    with tempfile.TemporaryDirectory() as workdir:
        histories = {name: commit_history(name, workdir) for name in names}
    languages = {name: list(api(f"/repos/{LOGIN}/{name}/languages")) for name in names}
    save(summarise(total, days, histories, languages))


if __name__ == "__main__":
    main()
