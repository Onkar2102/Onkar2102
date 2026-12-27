"""Draw the profile graphics in assets/ from data/profile.json and data/questions.json.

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


# --- Hero: a small evolutionary search on a fitness landscape ----------------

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
    a speciated search. Returns one track per population slot: a list of (parent, child) moves or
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
        width, height, box = NARROW, 400, (0, 122, NARROW, 278)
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
               f".g{{font-size:{17 if narrow else 19}px;fill:{t['soft']}}}")
    if narrow:
        name_x, name_y, words_y = 4, 52, 87
    else:
        name_x, name_y, words_y = 2, 150, 190
    body.append(text(name_x, name_y, "Onkar Shelar", "n"))
    body.append(text(name_x + 3, words_y, "Data  |  Dreams  |  Dharma", "g"))
    return svg(width, height, theme,
               "Onkar Shelar. Data, Dreams, Dharma. Beside the name, an evolutionary search climbs "
               "two peaks of a fitness landscape.", "".join(body), "".join(css))


# --- Questions: the problems behind the projects -------------------------------
# data/questions.json holds the words. Each picture below is a tiny moving
# sketch of its problem, drawn in a box 76 wide and 52 tall.

def ring(x, y, r, extra=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" {extra}/>'


def picture_breach():
    """Probes run at a wall. One gets through."""
    wall = "".join(f'<rect x="44" y="{2 + k * 10}" width="5" height="8" rx="1.5"/>' for k in range(5) if k != 2)
    probes = "".join(f'<g class="bump" style="animation-delay:{-k * .7:.1f}s">{ring(16 + k % 2 * 8, 6 + k * 10, 3)}</g>'
                     for k in range(5) if k != 2)
    return (f'<g opacity=".45">{wall}</g><g opacity=".6">{probes}</g>'
            f'<path d="M8 26H68" stroke="currentColor" stroke-width="1.5" stroke-dasharray="2 4" opacity=".6"/>'
            f'<g class="through">{ring(8, 26, 4.5)}</g>')


def picture_species():
    """Three separate clusters, each breathing on its own."""
    rng, out = random.Random(7), []
    for k, (cx, cy, n) in enumerate([(16, 17, 9), (57, 13, 7), (40, 40, 8)]):
        dots = "".join(ring(cx + 2.7 * math.sqrt(m) * math.cos(m * 2.4), cy + 2.7 * math.sqrt(m) * math.sin(m * 2.4),
                            round(rng.uniform(1.6, 2.5), 1)) for m in range(n))
        halo = ring(cx, cy, 12.5, 'fill="none" stroke="currentColor" stroke-opacity=".45"')
        out.append(f'<g class="breathe" style="transform-origin:{cx}px {cy}px;animation-delay:{-k * 1.6:.1f}s">{halo}{dots}</g>')
    return "".join(out)


def picture_circuit():
    """Three wires, two gates, two controlled links and a passing pulse."""
    wires = "".join(f"M2 {y}H74" for y in (10, 26, 42))
    pulses = "".join(f'<g class="pulse" style="animation-delay:{-k * 1.1:.1f}s">{ring(2, y, 2.4)}</g>'
                     for k, y in enumerate((10, 26, 42)))
    return (f'<path d="{wires}" stroke="currentColor" opacity=".5"/>{pulses}'
            '<path d="M36 10V26M58 26V42" stroke="currentColor" stroke-width="1.5"/>'
            '<rect x="12" y="3" width="14" height="14" rx="3"/><rect x="12" y="35" width="14" height="14" rx="3"/>'
            + ring(36, 10, 3.2) + ring(58, 42, 3.2)
            + ring(36, 26, 5, 'class="hollow"') + ring(58, 26, 5, 'class="hollow"')
            + '<path d="M36 21V31M31 26H41M58 21V31M53 26H63" stroke="currentColor" stroke-width="1.5"/>')


def picture_route():
    """A ride across a street grid."""
    grid = "".join(f"M{x} 2V50" for x in range(8, 76, 15)) + "".join(f"M2 {y}H74" for y in (8, 20, 32, 44))
    route = "M8 44H38V20H68V8"
    return (f'<path d="{grid}" stroke="currentColor" opacity=".25"/>'
            f'<path d="{route}" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
            + ring(8, 44, 4.5, 'class="hollow" stroke-width="2.5"') + ring(68, 8, 4.5)
            + f'<circle class="car" r="3.6" style="offset-path:path(\'{route}\')"/>')


def picture_flock():
    """Birds in formation."""
    birds = [(58, 26), (47, 19), (47, 33), (36, 12), (36, 40), (25, 5), (25, 47)]
    out = []
    for k, (x, y) in enumerate(birds):
        out.append(f'<path class="wing" style="transform-origin:{x}px {y}px;animation-delay:{-k * .23:.2f}s" '
                   f'd="M{x - 6} {y - 4}Q{x - 2} {y - 4} {x} {y}Q{x + 2} {y - 4} {x + 6} {y - 4}"/>')
    return f'<g class="drift" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">{"".join(out)}</g>'


def picture_commits():
    """Lines of text on the left, each sorted to a category on the right."""
    out = []
    for k, (length, target) in enumerate([(26, 2), (18, 0), (30, 1), (22, 2)]):
        y, ty = 6 + k * 13.3, 10 + target * 16
        out.append(f'<rect x="2" y="{y - 2:.1f}" width="{length}" height="4" rx="2" opacity=".55"/>'
                   f'<path class="sort" style="animation-delay:{k * .9:.1f}s" pathLength="1" fill="none" stroke="currentColor" '
                   f'stroke-width="1.5" d="M{length + 5} {y:.1f}C46 {y:.1f} 44 {ty} 60 {ty}"/>')
    return "".join(out) + "".join(f'<rect x="61" y="{y - 5}" width="13" height="10" rx="3"/>' for y in (10, 26, 42))


def picture_pipeline():
    """Scattered records on the left, orderly rows on the right."""
    rng = random.Random(12)
    loose = "".join(f'<g class="jiggle" style="animation-delay:{-k * .37:.2f}s">'
                    f'{ring(3 + k % 4 * 7 + rng.uniform(-2, 2), 5 + k // 4 * 10.5 + rng.uniform(-3.5, 3.5), 2.2)}</g>' for k in range(20))
    tidy = "".join(f'<rect x="{51 + c * 8.5}" y="{5 + row * 11.5:.1f}" width="6.5" height="7.5" rx="1.5"/>'
                   for row in range(4) for c in range(3))
    return (f'<g opacity=".55">{loose}</g><path class="flow" d="M33 26H44M40 21.5L45 26L40 30.5" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>{tidy}')


def picture_document():
    """A page read line by line, and the braces it turns into."""
    lines = "".join(f'<rect x="9" y="{9 + k * 7}" width="{(18, 14, 18, 10, 16)[k]}" height="3" rx="1.5" opacity=".5"/>' for k in range(5))
    facts = "".join(ring(56, y, 1.9) + f'<rect x="60" y="{y - 1.5}" width="{w}" height="3" rx="1.5"/>'
                    for y, w in ((16, 6), (26, 5), (36, 6)))
    return ('<rect x="3" y="2" width="30" height="48" rx="4" fill="none" stroke="currentColor" stroke-width="2"/>'
            f'{lines}<rect class="scan" x="5" y="7" width="26" height="7" rx="2" opacity=".45"/>'
            '<path d="M50 5Q46 5 46 10V21Q46 26 42 26Q46 26 46 31V42Q46 47 50 47M70 5Q74 5 74 10V21Q74 26 78 26Q74 26 74 31V42Q74 47 70 47" '
            f'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" transform="translate(-2 0)"/>{facts}')


def picture_target():
    """Columns against a stepped target line."""
    columns = "".join(f'<path class="grow" style="animation-delay:{k * .12:.2f}s;transform-origin:0 50px" '
                      f'd="{bar_up(4 + k * 14, 50 - h, 9, h, 2.5)}" opacity="{1 if h >= goal else .45}"/>'
                      for k, (h, goal) in enumerate(((20, 16), (13, 20), (30, 24), (24, 32), (42, 36))))
    return (f'{columns}<path d="M1 34H15V30H29V26H43V18H57V14H73" fill="none" stroke="currentColor" '
            'stroke-width="1.5" stroke-linejoin="round"/>')


PICTURE_CSS = (
    "@keyframes bump{0%,60%,100%{transform:none}30%{transform:translateX(16px)}}.bump{animation:bump 2.8s ease-in infinite}"
    "@keyframes through{0%{transform:none;opacity:0}10%{opacity:1}85%{opacity:1}100%{transform:translateX(60px);opacity:0}}"
    ".through{transform:translateX(56px);animation:through 4s ease-in-out infinite}"
    "@keyframes breathe{50%{transform:scale(.88)}}.breathe{animation:breathe 5s ease-in-out infinite}"
    "@keyframes pulse{to{transform:translateX(72px)}}.pulse{animation:pulse 3.4s linear infinite}"
    "@keyframes car{0%{offset-distance:0%}80%,100%{offset-distance:100%}}.car{offset-distance:55%;animation:car 5s ease-in-out infinite}"
    "@keyframes wing{50%{transform:scaleY(.35)}}.wing{animation:wing 1.5s ease-in-out infinite}"
    "@keyframes drift{50%{transform:translateX(7px)}}.drift{animation:drift 7s ease-in-out infinite}"
    "@keyframes sort{0%{stroke-dashoffset:1}25%,90%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}}"
    ".sort{stroke-dasharray:1;animation:sort 6s ease-out infinite backwards}"
    "@keyframes jiggle{50%{transform:translate(2px,-2px)}}.jiggle{animation:jiggle 3s ease-in-out infinite}"
    "@keyframes flow{50%{transform:translateX(3px)}}.flow{animation:flow 1.8s ease-in-out infinite}"
    "@keyframes scan{50%{transform:translateY(29px)}}.scan{animation:scan 5s ease-in-out infinite}"
    "@keyframes grow{from{transform:scaleY(0)}}.grow{animation:grow .9s cubic-bezier(.2,.8,.3,1) backwards}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def wrap(content, limit):
    lines = [""]
    for word in content.split():
        if len(lines[-1]) + len(word) + 1 > limit and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = f"{lines[-1]} {word}".strip()
    return lines


def questions(groups, theme, narrow):
    t = THEMES[theme]
    width = NARROW if narrow else WIDE
    body = [text(2, 22, "Questions I have worked on", "h")]
    y = 44
    for group in groups:
        color = t[group["color"]]
        body.append(f'<path d="M0 {y}H{width}" stroke="{t["grid"]}"/>')
        if narrow:
            body.append(text(2, y + 38, group["verb"], "v"))
            y += 56
            picture_x, words_x, limit = 2, 96, 42
        else:
            body.append(text(2, y + 47, group["verb"], "v"))
            y += 16
            picture_x, words_x, limit = 176, 280, 80
        for item in group["work"]:
            lines = wrap(item["question"], limit)
            block = 24 + 20 * len(lines) + 20
            row = max(block, 56) + (20 if narrow else 18)
            sketch = globals()["picture_" + item["picture"]]()
            body.append(f'<g transform="translate({picture_x} {y + 6})" fill="{color}" color="{color}">{sketch}</g>')
            body.append(text(words_x, y + 17, item["skill"], "s"))
            for k, line in enumerate(lines):
                body.append(text(words_x, y + 39 + 20 * k, line, "q"))
            body.append(text(words_x, y + 39 + 20 * len(lines), item["tools"]))
            y += row
        y += 4 if narrow else 0
    css = (f".v{{font-size:30px;font-weight:600;letter-spacing:-.02em;fill:{t['ink']}}}"
           f".s{{font-size:16px;font-weight:600;fill:{t['ink']}}}.q{{font-size:15px;fill:{t['ink']}}}"
           f".hollow{{fill:{t['surface']};stroke:currentColor}}" + PICTURE_CSS)
    title = "Questions I have worked on. " + " ".join(
        f"{item['skill']}: {item['question']}" for group in groups for item in group["work"])
    return svg(width, y, theme, title, "".join(body), css)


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

NIGHT_ENDS = 6  # commits from midnight until this hour are drawn in violet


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
            color = t["violet"] if h < NIGHT_ENDS else t["teal"]
            body.append(f'<path d="{bar_up(x0 + h * slot + 1.5, bottom - height, slot - 3, height)}" fill="{color}"/>')
        if h % 6 == 0:
            body.append(text(x0 + h * slot + 1.5, bottom + 19, name(h)))
    body.append(f'<path d="M{x0} {bottom + .5}H{x0 + width}" stroke="{t["mute"]}"/>')
    night = sum(hours[:NIGHT_ENDS])
    if night and peak >= 10:
        body.append(text(x0 + 2, top - 8, f"{night} after midnight", "b"))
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
    groups = json.loads((ROOT / "data" / "questions.json").read_text())
    for theme in THEMES:
        for narrow in (False, True):
            suffix = f"{theme}{'-narrow' if narrow else ''}.svg"
            (ASSETS / f"hero-{suffix}").write_text(hero(theme, narrow))
            (ASSETS / f"questions-{suffix}").write_text(questions(groups, theme, narrow))
            (ASSETS / f"activity-{suffix}").write_text(activity(data, theme, narrow))
            (ASSETS / f"rhythm-{suffix}").write_text(rhythm(data, theme, narrow))


if __name__ == "__main__":
    main()
