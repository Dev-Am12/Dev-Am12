#!/usr/bin/env python3
"""Regenerate the README cards. Standard library only.
Everything is fetched before anything is written, so a failed run keeps the last good cards."""
import collections, datetime as dt, html, json, os, pathlib, re, time, urllib.error, urllib.request

USER = os.environ.get("GH_USER", "Dev-Am12")
TOKEN = os.environ.get("GITHUB_TOKEN")
ASSETS = pathlib.Path(__file__).resolve().parent.parent / "assets"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
API = "https://api.github.com"
COLORS = {"Python": "#3572A5", "Rust": "#dea584", "HTML": "#e34c26", "TypeScript": "#3178c6",
          "Dart": "#00B4AB", "JavaScript": "#f1e05a", "Java": "#b07219", "CSS": "#663399",
          "C++": "#f34b7d", "C": "#555555", "Shell": "#89e051"}
CAPTIONS = ["Morning committer, allegedly.", "Peak output after lunch. Unexplained.",
            "Evenings are for finding out what broke.", "Most commits land at night. So do most bugs."]
SLOTS = ["Morning", "Afternoon", "Evening", "Night"]


def get(url, tries=12):
    headers = {"User-Agent": "profile-cards"}
    if url.startswith(API):
        headers["Accept"] = "application/vnd.github+json"
        if TOKEN:
            headers["Authorization"] = f"Bearer {TOKEN}"
    else:
        headers["X-Requested-With"] = "XMLHttpRequest"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code == 409:          # empty repository
                return "[]"
            if e.code not in (403, 429, 500, 502, 503) or attempt == tries - 1:
                raise
        except urllib.error.URLError:
            if attempt == tries - 1:
                raise
        time.sleep(3)


def pages(path):
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        batch = json.loads(get(f"{API}{path}{sep}per_page=100&page={page}"))
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def contributions(year=None):
    """Read the heading of the public profile graph: what a logged-out visitor sees."""
    query = f"?from={year}-01-01&to={year}-12-31" if year else ""
    page = get(f"https://github.com/users/{USER}/contributions{query}")
    m = re.search(r'id="js-contribution-activity-description"[^>]*>\s*([\d,]+)\s+contributions?', page)
    if not m:
        raise RuntimeError("contribution count not found; GitHub may have changed the page")
    return int(m.group(1).replace(",", ""))


def slot(hour):
    return 0 if 5 <= hour < 12 else 1 if 12 <= hour < 17 else 2 if 17 <= hour < 21 else 3


def collect():
    user = json.loads(get(f"{API}/users/{USER}"))
    this_year = dt.datetime.now(dt.timezone.utc).year
    total = sum(contributions(y) for y in range(int(user["created_at"][:4]), this_year + 1))
    year = contributions()
    repos = [r for r in pages(f"/users/{USER}/repos?type=owner")
             if not r["fork"] and not r["private"] and r["name"].lower() != USER.lower()]
    langs, hours, days, commits = collections.Counter(), collections.Counter(), collections.Counter(), 0
    for repo in repos:
        name = repo["full_name"]
        langs.update(json.loads(get(f"{API}/repos/{name}/languages")))
        for c in pages(f"/repos/{name}/commits?author={USER}"):
            if len(c["parents"]) > 1:  # skip merges
                continue
            when = dt.datetime.fromisoformat(c["commit"]["author"]["date"].replace("Z", "+00:00")).astimezone(IST)
            hours[slot(when.hour)] += 1
            days[when.weekday()] += 1
            commits += 1
    if not (total and year and repos and langs and commits):
        raise RuntimeError("got an empty result; keeping the previous cards")
    return dict(total=total, year=year, public=user["public_repos"], langs=langs,
                hours=hours, days=days, commits=commits)


def text(x, y, s, size, fill, extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{html.escape(str(s), quote=False)}</text>'


def rect(x, y, w, h, fill):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>'


def svg(label, body, border):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="260" height="250" viewBox="0 0 260 250" '
            f'role="img" aria-label="{html.escape(label)}" font-family="Segoe UI,Helvetica,Arial,sans-serif">'
            f'<rect x=".5" y=".5" width="259" height="249" rx="12" fill="none" stroke="{border}"/>{body}</svg>\n')


def render(d):
    files = {}
    bold = 'font-weight="600"'
    for theme, fg, muted, border, bar in [("light", "#1f2328", "#59636e", "#d1d9e0", "#3572A5"),
                                          ("dark", "#f0f6fc", "#9198a1", "#3d444d", "#6ea8dc")]:
        stats = [(d["total"], "total contributions"), (d["year"], "contributions, last 365 days"),
                 (d["public"], "public repos")]
        body = "".join(text(16, 57 + i * 68, f"{v:,}", 28, fg, bold) + text(16, 76 + i * 68, k, 12, muted)
                       for i, (v, k) in enumerate(stats))
        files[f"stats-{theme}.svg"] = svg(", ".join(f"{v} {k}" for v, k in stats), body, border)

        size = sum(d["langs"].values())
        rows = d["langs"].most_common(5)
        if len(d["langs"]) > 5:
            rows.append(("Other", size - sum(v for _, v in rows)))
        body, x = text(16, 28, "Languages", 13, fg, bold), 16
        for i, (name, v) in enumerate(rows):
            color, y = COLORS.get(name, "#8b949e"), 76 + i * 25
            body += rect(x, 44, 228 * v / size, 8, color)
            x += 228 * v / size
            body += f'<circle cx="20" cy="{y - 4}" r="4" fill="{color}"/>' + text(30, y, name, 12, fg)
            body += text(244, y, f"{100 * v / size:.1f}%", 12, muted, 'text-anchor="end"')
        body += text(16, 232, "By bytes, public repos, forks excluded", 11, muted)
        label = "Languages: " + ", ".join(f"{n} {100 * v / size:.1f}%" for n, v in rows)
        files[f"langs-{theme}.svg"] = svg(label, body, border)

        body = text(16, 28, "Coding rhythm", 13, fg, bold)
        for i, name in enumerate(SLOTS):
            y, w = 44 + i * 17, 130 * d["hours"][i] / max(d["hours"].values())
            body += text(16, y + 9, name, 11, muted) + rect(84, y + 2, w, 8, bar)
            body += text(89 + w, y + 9, d["hours"][i], 10, muted)
        for i, letter in enumerate("MTWTFSS"):
            h = 48 * d["days"][i] / max(d["days"].values())
            body += rect(16 + i * 34, 180 - h, 24, h, bar)
            body += text(28 + i * 34, 194, letter, 10, muted, 'text-anchor="middle"')
        peak = max(range(4), key=lambda i: d["hours"][i])
        foot = f'{d["commits"]:,} commits, IST, public non-fork repos'
        body += text(16, 216, foot, 11, muted)
        body += text(16, 234, CAPTIONS[peak], 10.5, fg, 'font-style="italic"')
        files[f"rhythm-{theme}.svg"] = svg(f"Coding rhythm: {foot}. {CAPTIONS[peak]}", body, border)
    return files


if __name__ == "__main__":
    data = collect()
    files = render(data)
    ASSETS.mkdir(exist_ok=True)
    for name, content in files.items():
        (ASSETS / name).write_text(content, encoding="utf-8")
    print(json.dumps({**data, "langs": dict(data["langs"].most_common()),
                      "hours": {SLOTS[i]: data["hours"][i] for i in range(4)},
                      "days": [data["days"][i] for i in range(7)]}))
