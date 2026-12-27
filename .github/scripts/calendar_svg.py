"""Render two public GitHub contribution calendars as one rolling year."""

from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen


ACCOUNTS = ("omgupta2202", "om-nickelfox")

THEMES = {
    "light": (
        "#1f2328",
        "#59636e",
        "#d1d9e0",
        ("#eff2f5", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
    ),
    "dark": (
        "#f0f6fc",
        "#b1bac4",
        "#3d444d",
        ("#151b23", "#0e4429", "#006d32", "#26a641", "#39d353"),
    ),
}
DAY = timedelta(days=1)


class PublicCalendar(HTMLParser):
    """Pair each public day cell with its tooltip by ID, independent of layout."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.totals = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "td" and "data-date" in fields:
            self.cells[fields["id"]] = date.fromisoformat(fields["data-date"])
        if tag == "tool-tip":
            self.current = self.cells.get(fields.get("for"))

    def handle_data(self, data):
        if self.current is None:
            return
        match = re.match(r"^\s*(No|[0-9,]+) contributions? on ", data)
        if match:
            if self.current in self.totals:
                raise ValueError("Duplicate contribution date")
            raw = match.group(1)
            self.totals[self.current] = 0 if raw == "No" else int(raw.replace(",", ""))

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.current = None


def fetch():
    for login in ACCOUNTS:
        # Read the same anonymous view visitors see. No account credentials.
        request = Request(
            f"https://github.com/users/{login}/contributions",
            headers={"Accept-Language": "en-US", "User-Agent": "GitHubProfileCalendar/1.0"},
        )
        with urlopen(request, timeout=30) as response:
            parser = PublicCalendar()
            parser.feed(response.read().decode("utf-8"))
            parser.close()
        if len(parser.totals) < 365 or len(parser.cells) != len(parser.totals):
            raise ValueError(f"Incomplete public calendar for {login}")
        yield parser.totals


def combine(first, second):
    # Use complete dates from both accounts. Never replace a missing day with zero.
    end = min(max(first), max(second))
    dates = [end - DAY * n for n in range(364, -1, -1)]
    if any(d not in first or d not in second for d in dates):
        raise ValueError("Missing days in a contribution calendar")
    return {d: first[d] + second[d] for d in dates}


def pretty(d):
    return f"{d:%b} {d.day}, {d.year}"


def render(counts, theme):
    ink, muted, border, colors = THEMES[theme]
    start, end = min(counts), max(counts)
    sunday = start - DAY * ((start.weekday() + 1) % 7)
    active = sorted(n for n in counts.values() if n)
    # Three quartiles divide nonzero counts into four green shades.
    cuts = [active[(len(active) - 1) * i // 4] for i in (1, 2, 3)] if active else []
    total = sum(active)
    heading = f"{total:,} contributions"
    period = f"{pretty(start)} – {pretty(end)}"
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 870 205" width="870" height="205" role="img" aria-labelledby="title desc">',
        f'<title id="title">{heading} across {len(active)} active days</title>',
        f'<desc id="desc">GitHub activity for omgupta2202 and om-nickelfox from {period}. Each square represents a day.</desc>',
        f'<rect x=".5" y=".5" width="869" height="204" rx="9" fill="none" stroke="{border}"/>',
        f'<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" font-size="12" fill="{muted}">',
        f'<text x="18" y="28" font-weight="600" font-size="16" fill="{ink}">{heading}</text>',
        f'<text x="852" y="28" text-anchor="end" font-size="13">{period}</text>',
    ]

    def square(x, y, level, label=""):
        title = f"<title>{label}</title>" if label else ""
        out.append(
            f'<rect x="{x}" y="{y}" width="12" height="12" rx="2.4" fill="{colors[level]}" stroke="{ink}" stroke-opacity=".08">{title}</rect>'
        )

    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="18" y="{74 + row * 15}">{name}</text>')
    for d, count in counts.items():
        col, row = divmod((d - sunday).days, 7)
        x, y = 59 + col * 15, 64 + row * 15
        if d.day == 1 and col < 52:
            out.append(f'<text x="{x}" y="53">{d:%b}</text>')
        level = 1 + sum(count > cut for cut in cuts) if count else 0
        square(x, y, level, f"{d}: {count} contribution{'s' if count != 1 else ''}")
    out.append(f'<text x="18" y="189">{len(active)} active days</text>')
    out.append('<text x="703" y="189">Less</text>')
    for i in range(5):
        square(736 + 15 * i, 179, i)
    out.append('<text x="852" y="189" text-anchor="end">More</text></g></svg>')
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    calendar = combine(*fetch())
    for theme in THEMES:
        (target / f"contributions-{theme}.svg").write_text(
            render(calendar, theme), encoding="utf-8"
        )
    print(f"{min(calendar)} to {max(calendar)}: {sum(calendar.values()):,} combined contributions.")
