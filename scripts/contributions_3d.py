"""Draw the GitHub contribution calendar as a 3D (isometric) SVG.

Usage: GITHUB_TOKEN=... python scripts/contributions_3d.py <github-username>
Writes assets/contributions-3d-light.svg and assets/contributions-3d-dark.svg.
Uses only the Python standard library.
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from math import sqrt
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
QUERY = """query($login: String!) { user(login: $login) { contributionsCollection {
  contributionCalendar { weeks { contributionDays { date contributionCount contributionLevel } } }
} } }"""
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]

THEMES = {
    "light": {"levels": ["#e6eaef", "#aceebb", "#4ac26b", "#2da44e", "#116329"],
              "base": "#f6f8fa", "edge": "#d1d9e0", "text": "#1f2328", "muted": "#59636e"},
    "dark": {"levels": ["#262c36", "#12602b", "#1f7d38", "#2ea043", "#56d364"],
             "base": "#151b23", "edge": "#3d444d", "text": "#f0f6fc", "muted": "#9198a1"},
}

WIDTH, HEIGHT = 900, 548
A, B = 13.4, 6.7            # half width and half height of one day tile
LEFT, TOP = 142, 94         # screen position of the first day
MAX_BLOCK, FLAT = 92, 3     # tallest block and the thickness of an empty day


def fetch_days(login, token):
    """Return [(date, count, level)] for the last year, oldest first."""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": "contributions-3d"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors") or not body["data"]["user"]:
        sys.exit(f"GitHub API error: {body.get('errors') or 'user not found'}")
    calendar = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return [(date.fromisoformat(d["date"]), d["contributionCount"], LEVELS.index(d["contributionLevel"]))
            for week in calendar["weeks"] for d in week["contributionDays"]]


def shade(color, factor):
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * factor):02x}" for i in (1, 3, 5))


def project(week, day, height=0):
    return LEFT + (week - day) * A, TOP + (week + day) * B - height


def polygon(points, fill, extra=""):
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polygon points="{path}" fill="{fill}"{extra}/>'


def box(w0, d0, w1, d1, height, color, bottom=0):
    """A block seen from the front: two visible sides and the top."""
    left = [project(w0, d1, bottom), project(w1, d1, bottom), project(w1, d1, height), project(w0, d1, height)]
    right = [project(w1, d0, bottom), project(w1, d1, bottom), project(w1, d1, height), project(w1, d0, height)]
    top = [project(w0, d0, height), project(w1, d0, height), project(w1, d1, height), project(w0, d1, height)]
    return polygon(left, shade(color, .84)) + polygon(right, shade(color, .68)) + polygon(top, color)


def longest_streak(days):
    best = run = 0
    for _, count, _ in days:
        run = run + 1 if count else 0
        best = max(best, run)
    return best


def plural(n, word):
    return word if n == 1 else word + "s"


def render(days, theme):
    colors = THEMES[theme]
    start = days[0][0] - timedelta(days=(days[0][0].weekday() + 1) % 7)   # weeks begin on Sunday
    total = sum(count for _, count, _ in days)
    active = sum(1 for _, count, _ in days if count)
    peak_day, peak, _ = max(days, key=lambda d: d[1])
    streak = longest_streak(days)
    weeks = (days[-1][0] - start).days // 7 + 1

    base = box(-.45, -.45, weeks + .35, 7.35, 0, colors["base"], bottom=-9)
    blocks, labels, last_label = [], [], -9
    for day, count, level in days:
        week, weekday = divmod((day - start).days, 7)
        # Square-root scale: one very busy day does not flatten all the others.
        height = FLAT + (MAX_BLOCK - FLAT) * sqrt(count / peak) if count else FLAT
        shape = box(week, weekday, week + .86, weekday + .86, height, colors["levels"][level])
        blocks.append((week + weekday, week, shape))
        if day.day <= 7 and weekday == 0 and week - last_label > 2:
            x, y = project(week, 7.35)
            labels.append(f'<text x="{x - 6:.1f}" y="{y + 27:.1f}" text-anchor="middle" font-size="14" '
                          f'fill="{colors["muted"]}">{day:%b}</text>')
            last_label = week
    blocks.sort(key=lambda b: b[:2])   # far blocks first, so near ones cover them

    def stat(x, y, value, label, anchor):
        return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="32" font-weight="700" '
                f'fill="{colors["text"]}">{value}</text>'
                f'<text x="{x}" y="{y + 23}" text-anchor="{anchor}" font-size="15" '
                f'fill="{colors["muted"]}">{label}</text>')

    stats = (stat(868, 52, f"{total:,}", plural(total, "contribution") + " in the last year", "end")
             + stat(868, 122, active, "active " + plural(active, "day"), "end")
             + stat(32, 438, f"{streak} {plural(streak, 'day')}", "longest streak", "start")
             + stat(32, 508, peak, f"on the busiest day, {peak_day.day} {peak_day:%b %Y}", "start"))
    summary = (f"3D contribution calendar: {total} {plural(total, 'contribution')} on {active} {plural(active, 'day')} in the last year, "
               f"longest streak {streak} {plural(streak, 'day')}, busiest day {peak}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{summary}">'
        f'<title>{summary}</title>'
        '<g font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',Helvetica,Arial,sans-serif">'
        f'<g stroke="{colors["edge"]}" stroke-width=".6">{base}</g>'
        + "".join(b[2] for b in blocks) + "".join(labels) + stats + "</g></svg>\n")


def main():
    if len(sys.argv) != 2 or not os.environ.get("GITHUB_TOKEN"):
        sys.exit(__doc__)
    days = fetch_days(sys.argv[1], os.environ["GITHUB_TOKEN"])
    for theme in THEMES:
        (ASSETS / f"contributions-3d-{theme}.svg").write_text(render(days, theme), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
