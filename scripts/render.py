"""Draw the profile graphics in assets/ from data/profile.json.

Every graphic is written four times: light and dark, wide and narrow. The
README picks one with <picture>. Fonts are embedded, so nothing is loaded from
another site when somebody opens the profile.
"""
import base64
import json
import math
import random
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

THEMES = {
    "light": dict(surface="#ffffff", ink="#1f2328", soft="#59636e", grid="#d8dee4",
                  mute="#8c959f", teal="#00897a", orange="#e8590c", violet="#6a4ce2", contour="#00897a"),
    "dark": dict(surface="#0d1117", ink="#f0f6fc", soft="#9198a1", grid="#262c34",
                 mute="#656c76", teal="#0fa793", orange="#e8682a", violet="#9887ef", contour="#0fa793"),
}
# Markup and tooling say little about what a project is about.
HIDDEN_LANGUAGES = {"HTML", "CSS", "Shell", "Batchfile", "Dockerfile", "Makefile"}
WIDE, NARROW = 860, 420


def font_css():
    faces = []
    for weight in (400, 600):
        data = (ASSETS / "fonts" / f"instrument-sans-{weight}.woff2").read_bytes()
        faces.append(
            f"@font-face{{font-family:IS;font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{base64.b64encode(data).decode()})}}"
        )
    return "".join(faces)


FONTS = font_css()


def svg(width, height, theme, title, body, css=""):
    t = THEMES[theme]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title><style>{FONTS}"
        f"text{{font-family:IS,system-ui,sans-serif;font-size:13px;fill:{t['soft']}}}"
        f".h{{font-size:19px;font-weight:600;fill:{t['ink']}}}"
        f".b{{font-weight:600;fill:{t['ink']}}}"
        f".o{{paint-order:stroke;stroke:{t['surface']};stroke-width:5px;stroke-linejoin:round}}"
        f"{css}</style>{body}</svg>\n"
    )


def text(x, y, content, cls="", anchor="start", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" {extra}>'
            f"{escape(str(content))}</text>")


def text_width(content, size=13):
    return len(content) * size * 0.55


def nice_date(iso, day=False):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}" if day else f"{d:%b %Y}"


# --- Hero: a small evolutionary search on a fitness landscape ---------------

PEAKS = [(0.70, 0.30, 0.20, 1.00), (0.33, 0.66, 0.17, 0.86),
         (0.93, 0.80, 0.13, 0.55), (0.16, 0.16, 0.13, 0.42)]
GENERATIONS = 9
STEP = 1.3  # seconds per generation
HOLD = 5.0  # seconds to rest on the final population


def fitness(x, y):
    return sum(a * math.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * s * s))
               for px, py, s, a in PEAKS)


def nearest_peak(x, y):
    return min(range(len(PEAKS)), key=lambda k: math.dist((x, y), PEAKS[k][:2]))


def evolve():
    """A seeded steady-state search with two niches.

    Each niche keeps to the slopes around its own peak, as species do in
    ToxSearch-S. Returns one track per population slot: a list of (parent, child) moves or
    None for each generation, starting from the slot's first position.
    """
    rng = random.Random(2102)
    niches = []
    for own, (px, py, *_) in enumerate(PEAKS[:2]):
        starts = []
        while len(starts) < 13:
            angle, radius = rng.uniform(0, math.tau), rng.uniform(0.2, 0.36)
            p = (px + radius * math.cos(angle), py + radius * math.sin(angle))
            inside = 0.03 < p[0] < 0.97 and 0.05 < p[1] < 0.95
            if inside and nearest_peak(*p) == own and all(math.dist(p, q) > 0.06 for q in starts):
                starts.append(p)
        niches.append(starts)
    tracks = []
    for species, starts in enumerate(niches):
        population, moves = list(starts), [[] for _ in starts]
        for _ in range(GENERATIONS):
            ranked = sorted(range(len(population)), key=lambda i: -fitness(*population[i]))
            parents = [population[i] for i in ranked[:7]]
            replaced = {}
            for slot in ranked[-5:]:
                parent = rng.choice(parents)
                child = (parent[0] + rng.gauss(0, 0.05), parent[1] + rng.gauss(0, 0.06))
                inside = 0.02 < child[0] < 0.98 and 0.04 < child[1] < 0.96
                if inside and nearest_peak(*child) == species and fitness(*child) > fitness(*population[slot]):
                    replaced[slot] = (parent, child)
            for slot, track in enumerate(moves):
                track.append(replaced.get(slot))
                if slot in replaced:
                    population[slot] = replaced[slot][1]
        tracks += [(species, start, track) for start, track in zip(starts, moves)]
    return tracks


def contours(place, levels, nx=84, ny=48):
    """Marching squares over the landscape, one path per level."""
    grid = [[fitness(i / nx, j / ny) for i in range(nx + 1)] for j in range(ny + 1)]
    paths = []
    for level in levels:
        segments = []
        for j in range(ny):
            for i in range(nx):
                corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                values = [grid[b][a] for a, b in corners]
                cuts = []
                for k in range(4):
                    v, w = values[k], values[(k + 1) % 4]
                    if (v > level) != (w > level):
                        f = (level - v) / (w - v)
                        (a, b), (c, d) = corners[k], corners[(k + 1) % 4]
                        cuts.append(place((a + (c - a) * f) / nx, (b + (d - b) * f) / ny))
                for k in range(0, len(cuts) - 1, 2):
                    segments.append((cuts[k], cuts[k + 1]))
        paths.append(join(segments))
    return paths


def join(segments):
    """Chain loose segments into polylines so the file stays small."""
    def key(p):
        return round(p[0], 2), round(p[1], 2)
    ends = {}
    for n, (a, b) in enumerate(segments):
        ends.setdefault(key(a), []).append(n)
        ends.setdefault(key(b), []).append(n)
    used, out = set(), []
    for n in range(len(segments)):
        if n in used:
            continue
        used.add(n)
        line = list(segments[n])
        for _ in range(2):
            while True:
                follow = [m for m in ends[key(line[-1])] if m not in used]
                if not follow:
                    break
                used.add(follow[0])
                a, b = segments[follow[0]]
                line.append(b if key(a) == key(line[-1]) else a)
            line.reverse()
        out.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in line))
    return "".join(out)


def hero(theme, narrow):
    t = THEMES[theme]
    if narrow:
        width, height, box = NARROW, 356, (0, 78, NARROW, 278)
    else:
        width, height, box = WIDE, 300, (300, 0, 560, 300)

    def place(x, y):
        return box[0] + x * box[2], box[1] + y * box[3]

    body = ['<defs><linearGradient id="f" gradientUnits="userSpaceOnUse" '
            + (f'x1="0" y1="{box[1]}" x2="0" y2="{box[1] + 70}">' if narrow
               else f'x1="{box[0]}" y1="0" x2="{box[0] + 170}" y2="0">')
            + '<stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient>'
            f'<mask id="m"><rect width="{width}" height="{height}" fill="url(#f)"/></mask></defs>',
            '<g mask="url(#m)">']
    levels = [0.08 + 0.092 * n for n in range(10)]
    for n, path in enumerate(contours(place, levels)):
        body.append(f'<path d="{path}" fill="none" stroke="{t["contour"]}" '
                    f'stroke-opacity="{0.16 + 0.045 * n:.2f}" stroke-width="1"/>')

    total = GENERATIONS * STEP + HOLD
    css, trails, dots = [], [], []

    def pct(seconds):
        return f"{100 * seconds / total:.2f}%"

    for n, (species, start, moves) in enumerate(evolve()):
        color = t["teal"] if species == 0 else t["orange"]
        x, y = place(*start)
        frames = [f"0%{{transform:translate({x:.1f}px,{y:.1f}px);opacity:1}}"]
        for g, move in enumerate(moves):
            begin = g * STEP + 0.02 * n
            if not move:
                continue
            (px, py), (cx, cy) = place(*move[0]), place(*move[1])
            here = f"transform:translate({x:.1f}px,{y:.1f}px)"
            parent = f"transform:translate({px:.1f}px,{py:.1f}px)"
            frames += [f"{pct(begin)}{{{here};opacity:1}}",
                       f"{pct(begin + .25)}{{{here};opacity:0}}",
                       f"{pct(begin + .26)}{{{parent};opacity:0}}",
                       f"{pct(begin + .4)}{{{parent};opacity:1}}"]
            x, y = cx, cy
            frames.append(f"{pct(begin + 1.0)}{{transform:translate({x:.1f}px,{y:.1f}px);opacity:1}}")
            trail = f"l{n}_{g}"
            length = math.dist((px, py), (cx, cy)) + 1
            trails.append(f'<path id="{trail}" d="M{px:.1f} {py:.1f}L{cx:.1f} {cy:.1f}" stroke="{color}" '
                          f'stroke-dasharray="{length:.1f}"/>')
            css.append(f"@keyframes {trail}{{0%,{pct(begin + .4)}{{stroke-dashoffset:{length:.1f}}}"
                       f"{pct(begin + 1)},100%{{stroke-dashoffset:0}}}}"
                       f"#{trail}{{animation:{trail} {total:.1f}s linear infinite}}")
        end = f"transform:translate({x:.1f}px,{y:.1f}px)"
        frames.append(f"100%{{{end};opacity:1}}")
        css.append(f"@keyframes d{n}{{{''.join(frames)}}}#d{n}{{{end};animation:d{n} {total:.1f}s ease-in-out infinite}}")
        dots.append(f'<circle id="d{n}" r="4.5" fill="{color}" stroke="{t["surface"]}" stroke-width="1.5"/>')
    body.append(f'<g fill="none" stroke-width="1.5" stroke-opacity=".5" stroke-linecap="round">{"".join(trails)}</g>')
    body.append(f'<g class="p">{"".join(dots)}</g></g>')

    # Fade the whole population at the loop point instead of snapping back.
    css.append(f"@keyframes loop{{0%{{opacity:0}}3%{{opacity:1}}96%{{opacity:1}}100%{{opacity:0}}}}"
               f".p{{animation:loop {total:.1f}s linear infinite}}")
    css.append("@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    css.append(f".n{{font-size:{46 if narrow else 58}px;font-weight:600;fill:{t['ink']};letter-spacing:-.03em}}"
               )
    if narrow:
        body.append(text(4, 52, "Onkar Shelar", "n"))
    else:
        body.append(text(2, 170, "Onkar Shelar", "n"))
    return svg(width, height, theme,
               "Onkar Shelar. Beside the name, an evolutionary search climbs "
               "two peaks of a fitness landscape.", "".join(body), "".join(css))


# --- Triad: Data, Dreams, Dharma ---------------------------------------------
# Three pictures drawn in the same dots, each centred on (0, 0) and about
# 200 wide and 150 tall.

def dot(x, y, r, extra=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}"{extra}/>'


def data_picture(hours):
    """My commits by hour of day, stacked as dots that drop into place."""
    pitch = 8.4
    per_dot = max(1, math.ceil(max(hours) / 16))
    out = [f'<path d="M{-12 * pitch:.1f} 72H{12 * pitch:.1f}" stroke="currentColor" stroke-opacity=".45"/>']
    for hour, n in enumerate(hours):
        column = "".join(dot((hour - 11.5) * pitch, 65 - k * pitch, 3) for k in range(math.ceil(n / per_dot)))
        if column:
            out.append(f'<g class="drop" style="animation-delay:{hour * .06:.2f}s">{column}</g>')
    return "".join(out)


def dreams_picture():
    """A crescent moon and a few stars over a slow swell."""
    out, pitch = [], 6.6
    for row in range(-7, 8):
        for col in range(-8, 9):
            x, y = (col + (row % 2) / 2) * pitch, row * pitch * .87
            if math.hypot(x, y) <= 37 and math.hypot(x - 17, y + 8) > 33:
                out.append(dot(x + 6, y - 32, 2.5))
    for n, (x, y, r) in enumerate([(-82, -52, 2), (-56, -18, 1.5), (-44, -66, 1.5), (30, -44, 2),
                                   (62, -64, 1.5), (84, -30, 2.2), (54, -12, 1.5), (-88, -8, 1.5)]):
        out.append(dot(x, y, r, f' class="star" style="animation-delay:{-n * .9:.1f}s"'))
    for row in range(4):
        for col in range(24):
            phase = col / 24 * 2 + row * .1
            y = 24 + row * 14 + 4 * math.sin(math.tau * phase)
            out.append(dot((col - 11.5) * 8.4, y, 2.8 - row * .4,
                           f' class="wave" opacity="{1 - row * .22:.2f}" style="animation-delay:{-phase * 6 % 6 - 6:.2f}s"'))
    return "".join(out)


def dharma_picture():
    """The dharma wheel with twenty-four spokes, turning slowly."""
    out = ['<g fill="none" stroke="currentColor"><circle r="72" stroke-width="2"/>'
           '<circle r="58" stroke-opacity=".5"/><circle r="13" stroke-width="2"/></g>', dot(0, 0, 4.5)]
    for spoke in range(24):
        c, s = math.cos(math.tau * spoke / 24), math.sin(math.tau * spoke / 24)
        out.append(f'<path d="M{13 * c:.1f} {13 * s:.1f}L{58 * c:.1f} {58 * s:.1f}" stroke="currentColor" stroke-opacity=".6"/>')
        out.append(dot(65 * c, 65 * s, 3))
        out.append(dot(40 * c, 40 * s, 2.2))
    return f'<g class="wheel">{"".join(out)}</g>'


def triad(data, theme, narrow):
    t = THEMES[theme]
    pictures = [("Data", t["teal"], data_picture(data["hours"])),
                ("Dreams", t["violet"], dreams_picture()),
                ("Dharma", t["orange"], dharma_picture())]
    width, height = (NARROW, 540) if narrow else (WIDE, 254)
    body = []
    for n, (word, color, picture) in enumerate(pictures):
        if narrow:
            x, y, wx, wy, anchor = 112, 90 + n * 180, 252, 101 + n * 180, "start"
        else:
            x, y, anchor = 128 + n * 302, 102, "middle"
            wx, wy = x, 230
        body.append(f'<g transform="translate({x} {y})" fill="{color}" color="{color}">{picture}</g>')
        body.append(text(wx, wy, word, "w", anchor))
    css = (f".w{{font-size:{34 if narrow else 28}px;font-weight:600;fill:{t['ink']};letter-spacing:-.02em}}"
           "@keyframes drop{from{transform:translateY(-90px);opacity:0}}"
           ".drop{animation:drop .9s cubic-bezier(.2,.8,.3,1) both}"
           "@keyframes star{50%{opacity:.2}}.star{animation:star 7s ease-in-out infinite}"
           "@keyframes wave{50%{transform:translateY(-4px)}}.wave{animation:wave 6s ease-in-out infinite}"
           "@keyframes turn{to{transform:rotate(360deg)}}.wheel{animation:turn 90s linear infinite}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    return svg(width, height, theme,
               "Data, Dreams, Dharma. Data is my commits by hour of day, Dreams is a crescent moon over "
               "waves, Dharma is a wheel with twenty-four spokes.", "".join(body), css)


# --- Lineage: every repository on one timeline -------------------------------

def bead_radius(commits):
    return max(2.6, 1.75 * math.sqrt(commits))


def lineage(data, theme, narrow):
    t = THEMES[theme]
    width = NARROW if narrow else WIDE
    left, right = 16, width - 16
    repos = data["repos"]
    parents = {r["parent"] for r in repos if "parent" in r}
    family = [r for r in repos if r["name"] in parents or "parent" in r]
    others = [r for r in repos if r not in family]

    start = date.fromisoformat(min(r["first"] for r in repos)).replace(day=1)
    end = date.fromisoformat(data["updated"])
    span = (end - start).days or 1

    def px(day):
        return left + (right - left) * (day - start).days / span

    def middle(month):
        return min(date.fromisoformat(month + "-15"), end)

    top = 100 if narrow else 78
    family_gap, other_gap = 62, 36 if narrow else 27
    rows, y = {}, top + 30
    for r in family:
        rows[r["name"]] = y
        y += family_gap
    y += (16 if narrow else 2) if family else 0
    for r in others:
        rows[r["name"]] = y
        y += other_gap
    bottom = y - other_gap + 20
    height = bottom + 30

    count = sum(r["commits"] for r in repos)
    body = [text(2, 22, "How the work branches", "h"),
            text(2, 44, f"{count} commits across {len(repos)} public repositories, forks left out")]

    # Bead size key
    kx, ky = (2, 66) if narrow else (width - 262, 40)
    body.append(text(kx, ky, "Commits in a month"))
    kx += 128
    for n in (1, 10, 50):
        radius = bead_radius(n)
        body.append(f'<circle cx="{kx + radius:.1f}" cy="{ky - 4.5}" r="{radius:.1f}" fill="{t["mute"]}"/>')
        kx += 2 * radius + 5
        body.append(text(kx, ky, n))
        kx += text_width(str(n)) + 13

    # Year and half-year rules
    tick = date(start.year, 1, 1)
    while tick <= end:
        if tick >= start:
            x = px(tick)
            body.append(f'<path d="M{x:.1f} {top}V{bottom}" stroke="{t["grid"]}"/>')
            if right - x > 30:
                body.append(text(x + 5, bottom + 18, tick.year if tick.month == 1 else f"{tick:%b}"))
        tick = date(tick.year + (tick.month == 7), 1 if tick.month == 7 else 7, 1)
    body.append(f'<path d="M{left} {bottom}H{right}" stroke="{t["grid"]}"/>')

    # Branches first, so they leave from underneath the parent's beads.
    for r in sorted(family, key=lambda r: "parent" not in r) + others:
        y = rows[r["name"]]
        branch = "parent" in r
        in_family = r in family
        color = t["orange"] if branch else t["teal"] if in_family else t["mute"]
        months = [(middle(m), n) for m, n in r["months"].items()]
        x0, x1 = px(months[0][0]), px(months[-1][0])
        line_width = 2 if in_family else 1.5
        if branch:
            bx, by = px(date.fromisoformat(r["branched"])), rows[r["parent"]]
            bend = max(14, min(30, x0 - bx + 10))
            path = f"M{bx:.1f} {by}C{bx + bend * .5:.1f} {by} {bx + bend * .2:.1f} {y} {bx + bend:.1f} {y}H{x1:.1f}"
        else:
            path = f"M{x0:.1f} {y}H{x1:.1f}"
        body.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{line_width}" stroke-linecap="round"/>')
        for day, n in months:
            ring = f' stroke="{t["surface"]}" stroke-width="1.5"' if bead_radius(n) > 5 else ""
            body.append(f'<circle cx="{px(day):.1f}" cy="{y}" r="{bead_radius(n):.1f}" fill="{color}"{ring}/>')

        # Names: above the line for the main family and on phones, else at the tip.
        largest = max(bead_radius(n) for n in r["months"].values())
        size = text_width(r["name"], 13)
        if in_family:
            note = f"{r['commits']} commits"
            if branch:
                source = "" if narrow else f" from {r['parent']}"
                note += f" since branching{source}, {nice_date(r['branched'])}"
            if branch:
                # Below the row, where the branch leaves free space.
                lx = x0
                overflow = lx + text_width(f"{r['name']}  {note}") - right
                lx -= max(0, overflow)
                ly = y + largest + 17
            else:
                lx, ly = x0 - 4, y - largest - 9
            body.append(f'<text x="{lx:.1f}" y="{ly:.1f}" class="o"><tspan class="b">{escape(r["name"])}</tspan>'
                        f'<tspan dx="7">{escape(note)}</tspan></text>')
        elif narrow:
            lx = min(x0 - 4, right - size)
            body.append(text(max(left, lx), y - largest - 6, r["name"], "o"))
        else:
            tip = x1 + bead_radius(list(r["months"].values())[-1]) + 8
            if tip + size <= right:
                body.append(text(tip, y + 4.5, r["name"], "o"))
            else:
                body.append(text(x0 - bead_radius(months[0][1]) - 8, y + 4.5, r["name"], "o", "end"))
    title = f"Timeline of {len(repos)} repositories. " + " ".join(
        f"{r['name']}: {r['commits']} commits, {nice_date(r['first'])} to {nice_date(r['last'])}." for r in family)
    return svg(width, round(height), theme, title, "".join(body))


# --- Activity: contributions by week -----------------------------------------

def weekly(days):
    """Whole weeks starting on Sunday, matching GitHub's own calendar."""
    weeks = {}
    for iso, n in days.items():
        d = date.fromisoformat(iso)
        sunday = d - timedelta(days=(d.weekday() + 1) % 7)
        weeks[sunday] = weeks.get(sunday, 0) + n
    return sorted(weeks.items())


def nice_step(peak):
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if peak / step <= 4:
            return step
    return math.ceil(peak / 4000) * 1000


def bar_up(x, y, w, h, r=4):
    r = min(r, w / 2, h)
    return (f"M{x:.1f} {y + h:.1f}V{y + r:.1f}Q{x:.1f} {y:.1f} {x + r:.1f} {y:.1f}H{x + w - r:.1f}"
            f"Q{x + w:.1f} {y:.1f} {x + w:.1f} {y + r:.1f}V{y + h:.1f}Z")


def activity(data, theme, narrow):
    t = THEMES[theme]
    width = NARROW if narrow else WIDE
    weeks = weekly(data["days"])
    active = sum(1 for n in data["days"].values() if n)
    peak_index = max(range(len(weeks)), key=lambda i: weeks[i][1])
    peak = weeks[peak_index][1]

    left, right, top, bottom = 30, width - 4, 86, 236
    step = nice_step(peak)
    ceiling = max(step, peak)
    slot = (right - left) / len(weeks)
    bar = slot - 2 if narrow else min(slot - 4, 24)

    body = [text(2, 22, "The last twelve months", "h"),
            f'<text x="2" y="44"><tspan class="b">{data["contributions"]:,}</tspan> contributions on '
            f'<tspan class="b">{active}</tspan> days, by week</text>']
    value = 0
    while value <= ceiling:
        y = bottom - (bottom - top) * value / ceiling
        body.append(f'<path d="M{left} {y:.1f}H{right}" stroke="{t["grid"]}"/>')
        body.append(text(left - 8, y + 4.5, value, anchor="end"))
        value += step
    last_label = -99
    for i, (sunday, n) in enumerate(weeks):
        x = left + i * slot
        if n:
            h = (bottom - top) * n / ceiling
            color = t["orange"] if i == peak_index else t["teal"]
            body.append(f'<path d="{bar_up(x + (slot - bar) / 2, bottom - h, bar, h)}" fill="{color}"/>')
        first = sunday + timedelta(days=6)
        room = 56 if narrow else 40
        if first.day <= 7 and x - last_label >= room and right - x > 24:
            body.append(text(x, bottom + 19, f"{first:%b}"))
            last_label = x
    if peak:
        x = left + (peak_index + .5) * slot
        label = f"{peak} in the week of {weeks[peak_index][0]:%b} {weeks[peak_index][0].day}"
        near_end = x + text_width(label) > right
        body.append(text(x + (bar / 2 if near_end else -bar / 2), top - 9, label, "b", "end" if near_end else "start"))
    return svg(width, 262, theme,
               f"{data['contributions']} contributions in the last twelve months, on {active} days. "
               f"The busiest week had {peak}.", "".join(body))


# --- Rhythm and tools --------------------------------------------------------

def hours_panel(data, t, x0, width, y0):
    hours = data["hours"]
    most = max(hours) or 1
    peaks = [h for h in range(24) if hours[h] == most]
    peak = peaks[0]
    top, bottom = y0 + 78, y0 + 178
    slot = width / 24

    def name(h):
        return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"

    body = [text(x0 + 2, y0 + 22, "When commits land", "h"),
            text(x0 + 2, y0 + 44, "All commits by hour, Eastern time")]
    for h, n in enumerate(hours):
        if n:
            height = (bottom - top) * n / most
            color = t["orange"] if h in peaks else t["teal"]
            body.append(f'<path d="{bar_up(x0 + h * slot + 1.5, bottom - height, slot - 3, height)}" fill="{color}"/>')
        if h % 6 == 0:
            body.append(text(x0 + h * slot + 1.5, bottom + 19, name(h)))
    body.append(f'<path d="M{x0} {bottom + .5}H{x0 + width}" stroke="{t["mute"]}"/>')
    px = x0 + (peak + .5) * slot
    anchor = "end" if peak > 17 else "start" if peak < 6 else "middle"
    px += {"end": slot / 2, "start": -slot / 2, "middle": 0}[anchor]
    body.append(text(px, top - 8, f"{hours[peak]} at " + " and ".join(name(h) for h in peaks[:2]), "b", anchor))
    return "".join(body)


def languages_panel(data, t, x0, width, y0):
    ranked = [(l, n) for l, n in data["languages"].items() if l not in HIDDEN_LANGUAGES][:5]
    body = [text(x0 + 2, y0 + 22, "What it is written in", "h"),
            text(x0 + 2, y0 + 44, "Repositories using each language")]
    label = 126
    most = ranked[0][1] if ranked else 1
    y = y0 + 80
    for language, n in ranked:
        w = (width - label - 24) * n / most
        body.append(text(x0 + 2, y + 4.5, language))
        body.append(f'<path d="M{x0 + label} {y - 7}h{w - 4:.1f}q4 0 4 4v6q0 4 -4 4h-{w - 4:.1f}z" fill="{t["teal"]}"/>')
        body.append(text(x0 + label + w + 8, y + 4.5, n, "b"))
        y += 28
    return "".join(body)


def rhythm(data, theme, narrow):
    t = THEMES[theme]
    if narrow:
        width, height = NARROW, 430
        body = hours_panel(data, t, 2, NARROW - 6, 0) + languages_panel(data, t, 0, NARROW - 4, 226)
    else:
        width, height = WIDE, 206
        body = hours_panel(data, t, 2, 400, 0) + languages_panel(data, t, 460, 398, 0)
    named = ", ".join(f"{l} in {n}" for l, n in data["languages"].items() if l not in HIDDEN_LANGUAGES)
    return svg(width, height, theme, f"Commits by hour of day, and languages by repository: {named}.", body)


def main():
    data = json.loads((ROOT / "data" / "profile.json").read_text())
    for theme in THEMES:
        for narrow in (False, True):
            suffix = f"{theme}{'-narrow' if narrow else ''}.svg"
            (ASSETS / f"hero-{suffix}").write_text(hero(theme, narrow))
            (ASSETS / f"triad-{suffix}").write_text(triad(data, theme, narrow))
            (ASSETS / f"lineage-{suffix}").write_text(lineage(data, theme, narrow))
            (ASSETS / f"activity-{suffix}").write_text(activity(data, theme, narrow))
            (ASSETS / f"rhythm-{suffix}").write_text(rhythm(data, theme, narrow))


if __name__ == "__main__":
    main()
