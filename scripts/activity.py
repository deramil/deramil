"""Build the profile charts using only anonymous GitHub calendar counts."""
from collections import defaultdict
from datetime import date, timedelta
from html.parser import HTMLParser
from math import ceil, log10
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, urlopen

CALENDAR = "https://github.com/users/deramil/contributions"


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells, self.tips = {}, {}
        self.target = None
        self.total = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "td" and "data-date" in fields:
            self.cells[fields["id"]] = date.fromisoformat(fields["data-date"])
        if tag == "tool-tip" and fields.get("for", "").startswith("contribution-day-"):
            self.target = fields["for"]
        if tag == "h2" and fields.get("id") == "js-contribution-activity-description":
            self.target = "total"

    def handle_endtag(self, tag):
        if tag in ("tool-tip", "h2"):
            self.target = None

    def handle_data(self, data):
        if self.target is None:
            return
        match = re.match(r"\s*(No|[0-9,]+)\s+contributions?\b", data)
        if match:
            n = int(match[1].replace(",", "")) if match[1] != "No" else 0
            if self.target == "total":
                self.total = n
            else:
                self.tips[self.target] = n

    def counts(self):
        # Keep the previous graphic if a response is incomplete or GitHub changes the page.
        days = dict(sorted((d, self.tips[k]) for k, d in self.cells.items()))
        if not 365 <= len(days) <= 372 or (max(days)-min(days)).days+1 != len(days):
            raise ValueError("Incomplete calendar")
        if sum(days.values()) != self.total:
            raise ValueError("Calendar total mismatch")
        return days


def read_calendar():
    for attempt in range(3):
        try:
            page = Request(CALENDAR, headers={"Accept-Language": "en-US", "User-Agent": "deramil-profile-activity"})
            parser = Calendar()
            with urlopen(page, timeout=25) as response:
                parser.feed(response.read().decode("utf-8"))
            parser.close()
            return parser.counts()
        except (OSError, KeyError, ValueError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def summarize(days):
    weekly = defaultdict(int)
    longest = streak = 0
    active = 0
    for d, n in sorted(days.items()):
        streak = streak + 1 if n else 0
        longest = max(longest, streak)
        active += int(n > 0)
        # Match the Sunday-to-Saturday columns on the profile.
        weekly[d - timedelta(days=(d.weekday()+1) % 7)] += n
    return (sum(days.values()), active, longest, max(days.values())), list(weekly.items())


def curve(points):
    """Horizontal tangents at each sample keep the area inside the real range."""
    x, y = points[0]
    parts = [f"M{x:.1f} {y:.1f}"]
    for nx, ny in points[1:]:
        half = (x + nx) / 2
        parts.append(f"C{half:.1f} {y:.1f} {half:.1f} {ny:.1f} {nx:.1f} {ny:.1f}")
        x, y = nx, ny
    return "".join(parts)


def render(days, mobile=False):
    metrics, weeks = summarize(days)
    w, h = (600, 724) if mobile else (1200, 495)
    top, bottom = (441, 640) if mobile else (260, 416)
    x0, x1 = (71, 561) if mobile else (86, 1154)
    start, end = min(days), max(days)
    span = f'{start:%b %d, %Y} – {end:%b %d, %Y}'
    labels = ["Contributions", "Active days", "Longest streak", "Best day"]
    summary = (f'{span}. {metrics[0]:,} contributions across {metrics[1]} active days. '
               f'Longest streak: {metrics[2]} days. Best day: {metrics[3]} contributions.')
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="name detail">',
           '<title id="name">GitHub activity</title>', f'<desc id="detail">{summary}</desc>',
           """<defs>
<linearGradient id="panel" x1="0" y1="0" x2="1" y2=".6"><stop stop-color="#0b1422"/><stop offset="1" stop-color="#081425"/></linearGradient>
<linearGradient id="line"><stop stop-color="#419cff"/><stop offset=".54" stop-color="#38c9ff"/><stop offset="1" stop-color="#4ef2db"/></linearGradient>
<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#22dedf" stop-opacity=".46"/><stop offset="1" stop-color="#1391ff" stop-opacity=".03"/></linearGradient>
<style>
text{font-family:Arial,Helvetica,sans-serif}
.mono{font-family:Consolas,'Liberation Mono',monospace}
@media (prefers-reduced-motion:no-preference){.beacon{animation:pulse 3s ease-in-out infinite}}
@keyframes pulse{0%,100%{opacity:.13}50%{opacity:.44}}
</style></defs>""",
           f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="21" fill="url(#panel)" stroke="#1b3145" stroke-width="2"/>']
    add = out.append

    def text(x, y, value, size=21, color="#a9c1d9", weight=400, anchor="start", mono=False):
        cls = ' class="mono"' if mono else ''
        add(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" font-weight="{weight}" font-size="{size}"{cls}>{value}</text>')

    def line(x, y, ex, ey, color="#24364b", width=1.5, dash=""):
        dashed = f' stroke-dasharray="{dash}"' if dash else ''
        add(f'<path d="M{x} {y}L{ex} {ey}" stroke="{color}" stroke-width="{width}"{dashed}/>')

    add('<path d="M33 46H43L50 31L61 59L68 42H80" fill="none" stroke="#52e9e2" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>')
    text(95, 55, "GitHub activity", 34 if mobile else 31, "#f1f7fe", 700)
    text(34 if mobile else w-36, 98 if mobile else 54, span.upper(), 22 if mobile else 19,
         "#99b7d1", anchor="start" if mobile else "end", mono=True)
    rule = 121 if mobile else 82
    line(33, rule, w-33, rule)
    line(33, rule, 80, rule, "#56eeee", 2)
    for i, (label, n) in enumerate(zip(labels, metrics)):
        row, col = divmod(i, 2 if mobile else 4)
        x, y = 36+col*(290 if mobile else 293), rule+55+row*114
        if col:
            line(x-25, y-27, x-25, y+31)
        text(x, y+5, f'{n:,}'+('d' if i == 2 else ''), 48 if mobile else 46,
             "#56e9df" if not i else "#f2f7ff", 700)
        text(x, y+39, label, 25 if mobile else 22, "#bacfe3")
    text(34, top-38, "WEEKLY CONTRIBUTIONS", 22 if mobile else 18, "#75dedf", mono=True)
    values = [n for d, n in weeks]
    peak = max(1, max(values))
    if not mobile:
        text(x1, top-38, f"Peak week   {max(values):,}", 19, "#b8d7e8", anchor="end", mono=True)
    magnitude = 10 ** max(0, int(log10(peak)) - 1)
    step = max(1, ceil(peak / (3*5*magnitude)) * 5*magnitude)
    if peak < 16:
        step = ceil(peak / 3)
    ceiling = step * 3
    for i in range(4):
        y = round(bottom-(bottom-top)*i/3, 1)
        line(x0, y, x1, y, "#25394e", 1.3, "4 6" if i else "")
        text(x0-13, y+6, str(i*step), 19 if mobile else 17, "#90abc6", anchor="end", mono=True)
    pts = [(x0+(x1-x0)*i/(len(weeks)-1), bottom-(bottom-top)*n/ceiling) for i, n in enumerate(values)]
    d = curve(pts)
    add(f'<path d="{d}L{x1} {bottom}H{x0}Z" fill="url(#area)"/>')
    for width, opacity in [(11, .095), (4 if mobile else 3.5, 1)]:
        add(f'<path d="{d}" fill="none" stroke="url(#line)" stroke-width="{width}" stroke-linejoin="round" opacity="{opacity}"/>')
    for i, (x, y) in enumerate(pts):
        if values[i] and values[i] == max(values):
            add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="#50e5f8" opacity=".22"/>')
            add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#eaffff" stroke="#4edee5" stroke-width="2"/>')
    x, y = pts[-1]
    add(f'<circle class="beacon" cx="{x}" cy="{y:.1f}" r="13" fill="#4ef2db" opacity=".24"/>')
    add(f'<circle cx="{x}" cy="{y:.1f}" r="5" fill="#4ef2db"/>')
    last_x = -100
    for i, (day, _) in enumerate(weeks):
        x = round(pts[i][0])
        if i and day.month != weeks[i-1][0].month and x-last_x >= (105 if mobile else 58) and x1-x >= 8:
            text(x, bottom+40, day.strftime("%b"), 22 if mobile else 19, "#a9c1d9", anchor="middle", mono=True)
            last_x = x
    add("</svg>")
    return "\n".join(out)+"\n"


if __name__ == "__main__":
    days = read_calendar()
    directory = Path(sys.argv[1])
    for mobile, name in [(False, "activity.svg"), (True, "activity-mobile.svg")]:
        (directory / name).write_bytes(render(days, mobile).encode("utf-8"))
    print("Calendar total, active days, longest streak and best day:", summarize(days)[0])
