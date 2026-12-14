#!/usr/bin/env python3
"""Render the profile's Hack The Box zine card as self-contained SVGs.

Uses HTB's public profile endpoints (no token needed) and only the Python
standard library, so it runs as-is on a GitHub Actions runner. All lettering is
outlined (see glyphs.py), so nothing depends on fonts being installed.

    python3 scripts/htb_card.py <htb_user_id> <out_dir> [fallback_base_url]

Writes htb-badge-dark.svg and htb-badge-light.svg. If HTB can't be reached, the
previously published files are kept so the profile never shows a broken image.
"""
import datetime
import json
import math
import random
import sys
import urllib.request
from html import escape

import glyphs as G

API = "https://labs.hackthebox.com/api"
UA = {"User-Agent": "Mozilla/5.0 (htb-badge; github profile)", "Accept": "application/json"}

W, H = 680, 330
LIME = "#9FEF00"
TAPE = "#e9dfa8"

PAL = {
    "dark": dict(bg="#0d0d0d", ink="#f4f1e8", hash=LIME, strip="#efe9d8", strip_ink="#111111",
                 strip_dim="#6b675c", hand=LIME, dim="#9a9588", reg="#f4f1e8",
                 grain=1, grain_op=0.11),
    "light": dict(bg="#ebe7dc", ink="#0d0d0d", hash="#d6281e", strip="#0d0d0d", strip_ink="#efe9d8",
                  strip_dim="#9a9588", hand="#d6281e", dim="#6b675c", reg="#0d0d0d",
                  grain=0, grain_op=0.28),
}


# ---------------------------------------------------------------- data

def get(path):
    req = urllib.request.Request(API + path, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def get_bytes(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def collect(uid):
    p = get(f"/v4/profile/{uid}")["profile"]
    mac = get(f"/v4/profile/progress/machines/{uid}")["profile"]
    chal = get(f"/v4/profile/progress/challenges/{uid}")["profile"]
    sher = get(f"/v4/profile/progress/sherlocks/{uid}")["profile"]
    return {
        "name": p["name"],
        "ranking": p.get("ranking"),
        "machines": (mac["machine_owns"]["solved"], mac["machine_owns"]["total"]),
        "challenges": (chal["challenge_owns"]["solved"], chal["challenge_owns"]["total"]),
        "sherlocks": (sher["challenge_owns"]["solved"], sher["challenge_owns"]["total"]),
    }


# ---------------------------------------------------------------- outlined text

class Defs:
    """Collects each outlined glyph once and hands out <use> ids."""

    def __init__(self):
        self.paths = {}

    def use(self, font, ch):
        gl = G.FONTS[font]["glyphs"]
        if ch not in gl:
            ch = "?"
        gid = f"{font[0]}{ord(ch)}"
        self.paths[gid] = gl[ch][1]
        return gid

    def svg(self):
        return "".join(f'<path id="{k}" d="{v}"/>' for k, v in self.paths.items() if v)


def text_width(font, s, size, track=0.0):
    F = G.FONTS[font]
    k = size / F["upem"]
    gl = F["glyphs"]
    return sum(gl.get(c, gl["?"])[0] * k + track for c in s) - (track if s else 0)


def text(defs, font, s, x, y, size, fill, track=0.0, anchor="start"):
    F = G.FONTS[font]
    k = size / F["upem"]
    w = text_width(font, s, size, track)
    x0 = x - (w if anchor == "end" else w / 2 if anchor == "middle" else 0)
    pen, parts = 0.0, []
    for c in s:
        gl = F["glyphs"].get(c, F["glyphs"]["?"])
        if c != " " and gl[1]:
            parts.append(f'<use href="#{defs.use(font, c)}" x="{pen:.0f}"/>')
        pen += gl[0] + track / k
    return (f'<g transform="translate({x0:.1f} {y:.1f}) scale({k:.5f} {-k:.5f})" fill="{fill}">'
            + "".join(parts) + "</g>")


# ---------------------------------------------------------------- halftone cat sticker

def _quad(p0, c, p1, n=12):
    out = []
    for i in range(1, n + 1):
        t = i / n
        out.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1]))
    return out


CAT_D = "M -62 -8 L -70 -82 L -22 -50 Q 0 -57 22 -50 L 70 -82 L 62 -8 Q 70 50 0 78 Q -70 50 -62 -8 Z"
CAT_PTS = ([(-62, -8), (-70, -82), (-22, -50)] + _quad((-22, -50), (0, -57), (22, -50))
           + [(70, -82), (62, -8)] + _quad((62, -8), (70, 50), (0, 78)) + _quad((0, 78), (-70, 50), (-62, -8)))


def _inside(x, y, poly):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def cat_sticker(cx, cy, scale, rot):
    rng = random.Random(7)
    st = 4.6
    dots = []
    y, row = -86.0, 0
    while y < 82:
        x = -76 + (row % 2) * st / 2
        while x < 76:
            if _inside(x, y, CAT_PTS):
                d = 0.18 + 0.8 * min(1, max(0, (x * 0.45 + y * 0.75 + 70) / 150))
                if y < -42 and abs(x) > 28:
                    d = 0.92
                d += (rng.random() - 0.5) * 0.08
                r = st * 0.62 * math.sqrt(max(0, min(1, d)))
                dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}"/>')
            x += st
        y += st * 0.87
        row += 1
    o = [f'<g transform="translate({cx} {cy}) rotate({rot}) scale({scale})">',
         f'<path d="{CAT_D}" fill="#000" stroke="#000" stroke-width="14" stroke-linejoin="round" '
         f'transform="translate(4 5)" opacity=".35"/>',
         f'<path d="{CAT_D}" fill="#fff" stroke="#111" stroke-width="17.5" stroke-linejoin="round"/>',
         f'<path d="{CAT_D}" fill="#fff" stroke="#fff" stroke-width="14" stroke-linejoin="round"/>',
         '<g fill="#111">' + "".join(dots) + "</g>"]
    for x in (-27, 27):
        o.append(f'<circle cx="{x}" cy="6" r="21" fill="#fff" stroke="#111" stroke-width="4.5"/>')
    o.append('<path d="M -7 3 Q 0 -2 7 3" fill="none" stroke="#111" stroke-width="4.5"/>')
    for px, py in ((-23, 9), (31, 9)):
        o.append(f'<circle cx="{px}" cy="{py}" r="7" fill="#111"/><circle cx="{px - 2.5}" cy="{py - 2.5}" r="2" fill="#fff"/>')
    o.append('<path d="M -6 32 L 6 32 L 0 40 Z" fill="#ff5fa8" stroke="#111" stroke-width="2" stroke-linejoin="round"/>')
    o.append('<path d="M -12 50 Q 0 58 12 50" fill="none" stroke="#111" stroke-width="2.5" stroke-linecap="round"/>')
    for x1, y1, x2, y2 in ((-20, 40, -58, 34), (-20, 46, -58, 50), (20, 40, 58, 34), (20, 46, 58, 50)):
        o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#111" stroke-width="2" stroke-linecap="round"/>')
    o.append("</g>")
    return "".join(o)


def tape(x, y, rot):
    return (f'<rect x="{x}" y="{y}" width="72" height="22" fill="{TAPE}" opacity=".85" '
            f'transform="rotate({rot} {x + 36} {y + 11})"/>')


def torn(rng, x, y, w, h, fill, jag=4):
    pts = [(x + i, y + rng.random() * jag) for i in range(0, int(w) + 1, 7)]
    pts += [(x + w - i, y + h - rng.random() * jag) for i in range(0, int(w) + 1, 7)]
    return f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in pts)}" fill="{fill}"/>'


# ---------------------------------------------------------------- render

def render(d, theme):
    P = PAL[theme]
    rng = random.Random(3)
    defs = Defs()
    body = []

    body.append(f'<rect width="{W}" height="{H}" rx="10" fill="{P["bg"]}"/>')

    # registration marks
    for rx_, ry_ in ((18, 18), (662, 18), (18, 312), (662, 312)):
        body.append(f'<g stroke="{P["reg"]}" fill="none" opacity=".5"><circle cx="{rx_}" cy="{ry_}" r="6"/>'
                    f'<line x1="{rx_ - 10}" y1="{ry_}" x2="{rx_ + 10}" y2="{ry_}"/>'
                    f'<line x1="{rx_}" y1="{ry_ - 10}" x2="{rx_}" y2="{ry_ + 10}"/></g>')

    # sticker
    body.append(cat_sticker(116, 168, 1.15, -7))
    body.append(tape(56, 50, -24))

    # highlighter label
    label = "GLOBAL RANK / HACK THE BOX"
    lw = text_width("courier", label, 12, 1.5) + 18
    body.append('<g transform="rotate(-1.5 258 30)">'
                f'<rect x="258" y="30" width="{lw:.0f}" height="24" fill="{LIME}" filter="url(#rough)"/>'
                + text(defs, "courier", label, 267, 46, 12, "#0d0d0d", 1.5) + "</g>")

    # giant rank
    num = str(d["ranking"]) if d["ranking"] else "?"
    size = 150.0
    hw = text_width("anton", "#", size) + 6
    tw_ = hw + text_width("anton", num, size)
    if tw_ > 340:  # leave room for the handle running up the right edge
        size *= 340 / tw_
        hw = text_width("anton", "#", size) + 6
    body.append('<g filter="url(#rough)">'
                + text(defs, "anton", "#", 250, 190, size, P["hash"])
                + text(defs, "anton", num, 250 + hw, 190, size, P["ink"]) + "</g>")

    # handwritten handle
    body.append('<g transform="rotate(-93 646 304)">'
                + text(defs, "marker", f"({d['name']})", 646, 304, 24, P["hand"]) + "</g>")

    # torn typewriter strips
    rows = [("machines", "MACHINES ROOTED", 206, -0.8),
            ("challenges", "CHALLENGES SOLVED", 242, 0.6),
            ("sherlocks", "SHERLOCKS CLOSED", 278, -0.4)]
    for key, word, y, rot in rows:
        solved, total = d[key]
        n = str(solved)
        main = f"{n} {word}"
        tail = f"  / {total}"
        wm = text_width("courier", main, 15)
        w = wm + text_width("courier", tail, 15) + 34
        g = [f'<g transform="rotate({rot} 262 {y})">', torn(rng, 262, y, w, 28, P["strip"])]
        g.append(f'<rect x="272" y="{y + 5}" width="{text_width("courier", n, 15) + 8:.0f}" height="18" fill="{LIME}"/>')
        # number sits on lime (always dark ink); the words use the strip's own ink
        g.append(text(defs, "courier", n, 276, y + 20, 15, "#111111"))
        g.append(text(defs, "courier", main[len(n):], 276 + text_width("courier", n, 15), y + 20, 15, P["strip_ink"]))
        g.append(text(defs, "courier", tail, 276 + wm, y + 20, 15, P["strip_dim"]))
        g.append("</g>")
        body.append("".join(g))

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    body.append(text(defs, "courier", f"UPDATED {stamp}", 640, 322, 11, P["dim"], 1.5, "end"))

    c = P["grain"]
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-label="Hack The Box: {escape(d["name"])}, global rank {num}, '
        f'{d["machines"][0]} machines, {d["challenges"][0]} challenges, {d["sherlocks"][0]} sherlocks">'
        f'<title>Hack The Box: {escape(d["name"])}, rank #{num}</title>'
        "<defs>"
        '<filter id="rough"><feTurbulence type="fractalNoise" baseFrequency=".045" numOctaves="3" seed="2" result="n"/>'
        '<feDisplacementMap in="SourceGraphic" in2="n" scale="7"/></filter>'
        '<filter id="grain" x="0" y="0" width="100%" height="100%">'
        '<feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="5"/>'
        f'<feColorMatrix type="matrix" values="0 0 0 0 {c}  0 0 0 0 {c}  0 0 0 0 {c}  1.6 0 0 0 -0.62"/></filter>'
        f'<clipPath id="frame"><rect width="{W}" height="{H}" rx="10"/></clipPath>'
        + defs.svg() + "</defs>"
    )
    tail_ = (f'<rect width="{W}" height="{H}" filter="url(#grain)" opacity="{P["grain_op"]}"/>')
    return (head + '<g clip-path="url(#frame)">' + "".join(body) + tail_ + "</g></svg>\n")


# ---------------------------------------------------------------- cli

FILES = {
    "htb-badge-dark.svg": lambda d: render(d, "dark"),
    "htb-badge-light.svg": lambda d: render(d, "light"),
}


def main():
    """htb_card.py <htb_user_id> <out_dir> [fallback_base_url]"""
    uid, outdir = sys.argv[1], sys.argv[2].rstrip("/")
    fallback = sys.argv[3].rstrip("/") if len(sys.argv) > 3 else None
    try:
        data = collect(uid)
        out = {name: fn(data) for name, fn in FILES.items()}
    except Exception as e:  # keep the last good badge rather than publish nothing
        print(f"HTB fetch failed ({e}); keeping previous badge", file=sys.stderr)
        out = {}
        for name in FILES:
            try:
                out[name] = get_bytes(f"{fallback}/{name}").decode() if fallback else None
            except Exception:
                out[name] = None
    for name, svg in out.items():
        if svg:
            with open(f"{outdir}/{name}", "w", encoding="utf-8") as f:
                f.write(svg)
            print(f"wrote {outdir}/{name} ({len(svg) // 1024} KB)")


if __name__ == "__main__":
    main()
