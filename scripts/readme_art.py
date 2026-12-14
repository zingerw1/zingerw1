#!/usr/bin/env python3
"""Animated collage pieces for the profile README (same look as htb_banner.py).

    python3 scripts/readme_art.py <github_login> <out_dir> [fallback_base_url]
    python3 scripts/readme_art.py --stats '{"total":12345,"current":99,"longest":365}' <login> <out_dir>

Writes animated WebP files:
    tagline.webp          stop-motion "boil": stickers wobble, ransom tiles reshuffle
    link-blog.webp, link-htb.webp, link-linkedin.webp   three button stickers that wiggle
    streak.webp           tear-off calendar pages, numbers count up
    graph.webp            contribution calendar as halftone dots, a heron walks across eating them

Contribution data comes from GitHub's public contributions endpoint (no token).
If anything fails, the previously published files are kept.
Needs: pillow, numpy.
"""
import datetime as dt
import json
import math
import random
import re
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

import htb_banner as hb

W = 2000
OUTW = 1600                      # frames are saved at this width (crisp at README size, lighter files)
RED, BLUE, INK, CREAM, YELLOW, PINK, PAPER = hb.RED, hb.BLUE, hb.INK, hb.CREAM, hb.YELLOW, hb.PINK, (250, 246, 236)
FILES = ["tagline.webp", "link-blog.webp", "link-htb.webp", "link-linkedin.webp", "streak.webp", "graph.webp"]
UA = {"User-Agent": "Mozilla/5.0 (readme-art; github profile)"}


# ------------------------------------------------------------------ data

def _fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25).read().decode()


def contributions(login):
    """{date: count} for the whole life of the account, from GitHub's public calendar markup."""
    created = dt.date.fromisoformat(json.loads(_fetch(f"https://api.github.com/users/{login}"))["created_at"][:10])
    today = dt.datetime.now(dt.timezone.utc).date()
    days = {}
    for year in range(created.year, today.year + 1):
        html = _fetch(f"https://github.com/users/{login}/contributions?from={year}-01-01&to={year}-12-31")
        dates = {}
        for td in re.findall(r"<td\b[^>]*ContributionCalendar-day[^>]*>", html):
            m_d, m_i = re.search(r'data-date="([\d-]+)"', td), re.search(r'id="([^"]+)"', td)
            if m_d and m_i:
                dates[m_i.group(1)] = m_d.group(1)
        for ident, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>\s*([^<]*?)\s*</tool-tip>', html):
            if ident in dates:
                m = re.match(r"(\d+) contribution", text)
                days[dt.date.fromisoformat(dates[ident])] = int(m.group(1)) if m else 0
    return created, today, {d: c for d, c in days.items() if created <= d <= today}


def streaks(created, today, days):
    total = sum(days.values())
    longest, run, lstart, lbest = 0, 0, None, (None, None)
    d = created
    while d <= today:
        if days.get(d, 0) > 0:
            if run == 0:
                lstart = d
            run += 1
            if run > longest:
                longest, lbest = run, (lstart, d)
        else:
            run = 0
        d += dt.timedelta(days=1)
    d = today if days.get(today, 0) > 0 else today - dt.timedelta(days=1)
    cur, cend = 0, d
    while days.get(d, 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cstart = d + dt.timedelta(days=1)
    return dict(total=total, since=created, current=cur, current_start=cstart, current_end=cend,
                longest=longest, longest_start=lbest[0], longest_end=lbest[1], today=today)


def week_grid(today, days, weeks=53):
    """columns = weeks (Sun..Sat); cell is a count or None for days that haven't happened."""
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7) - dt.timedelta(weeks=weeks - 1)
    grid = []
    for c in range(weeks):
        col = []
        for r in range(7):
            d = start + dt.timedelta(weeks=c, days=r)
            col.append(None if d > today else days.get(d, 0))
        grid.append(col)
    return start, grid


def fmt(d):
    return f"{d.strftime('%b').upper()} {d.day}" if d else "-"


# ------------------------------------------------------------------ pieces

def tape(cv, cx, cy, rot, w=150, h=44, col=(233, 223, 168, 215)):
    t = Image.new("RGBA", (w, h), col)
    d = ImageDraw.Draw(t)
    for i in range(0, w, 7):
        d.line([(i, 0), (i + 2, 5)], fill=(255, 255, 255, 60))
        d.line([(i, h), (i + 2, h - 5)], fill=(255, 255, 255, 60))
    t = t.rotate(rot, Image.BICUBIC, expand=True)
    cv.paste(t, (int(cx - t.width / 2), int(cy - t.height / 2)), t)


def canvas(h):
    cv = Image.new("RGBA", (W, h), hb.NEWS + (255,))
    old = hb.H
    hb.H = h
    hb.newsprint(cv)
    hb.H = old
    return cv


def tear(w, h, color, seed, jag=7, pad=18):
    g = random.Random(seed)
    im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    pts = [(pad + i, pad + g.random() * jag) for i in range(0, w + 1, 11)]
    pts += [(pad + w - g.random() * jag, pad + j) for j in range(0, h + 1, 11)]
    pts += [(pad + i, pad + h - g.random() * jag) for i in range(w, -1, -11)]
    pts += [(pad + g.random() * jag, pad + j) for j in range(h, -1, -11)]
    ImageDraw.Draw(im).polygon(pts, fill=color + (255,))
    return im


def rr_sticker(text, fam, size, bg, fg, rot=0, padx=38, pady=20, radius=24, outline=8):
    f = hb.font(fam, size)
    w = int(hb.tw(text, f)) + padx * 2
    h = int(size) + pady * 2
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius, fill=255)
    bd = Image.new("RGBA", (w, h), bg + (255,))
    bd.putalpha(m)
    hb.draw_text(ImageDraw.Draw(bd), (w / 2, pady + size * 0.9), text, f, fg, 0, "m")
    return hb.with_edge(bd, m, outline).rotate(rot, Image.BICUBIC, expand=True)


def strip_text(text, fam, size, paper, ink, rot, seed, track=2, padx=34, pady=22):
    f = hb.font(fam, size)
    w = int(hb.tw(text, f, track)) + padx * 2
    h = int(size) + pady * 2
    t = tear(w, h, paper, seed)
    hb.draw_text(ImageDraw.Draw(t), (18 + padx, 18 + pady + size * 0.85), text, f, ink, track)
    return t.rotate(rot, Image.BICUBIC, expand=True)


def tape_text(text, size, rot, seed):
    f = hb.font("marker", size)
    w, h = int(hb.tw(text, f)) + 90, int(size) + 40
    g = random.Random(seed)
    t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(t)
    pts = [(0, 0)] + [(g.choice([0, 8, 4]), j) for j in range(8, h, 8)] + [(0, h), (w, h)] + \
          [(w - g.choice([0, 8, 4]), j) for j in range(h - 8, 0, -8)] + [(w, 0)]
    d.polygon(pts, fill=(236, 226, 176, 238))
    hb.draw_text(d, (45, 20 + size * 0.88), text, f, INK)
    return t.rotate(rot, Image.BICUBIC, expand=True)


def tiles_width(tiles):
    return sum((t.width if t else 0) + pad for t, _, pad in tiles)


def ransom_line(text, size, seed):
    tiles = []
    for wi, word in enumerate(text.split(" ")):
        tiles += hb._row_tiles(seed + wi, "", word, size)
    return tiles


def paste_tiles(cv, tiles, x, y):
    cx = x
    for t, jit, pad in tiles:
        if t:
            hb.shadowed_paste(cv, t, cx, y + jit, (3, 5, 3, 100))
            cx += t.width
        cx += pad


def out_frame(cv):
    im = hb.grain(cv, 14)
    return im.resize((OUTW, int(im.height * OUTW / im.width)), Image.LANCZOS)


def save_webp(frames, durations, path):
    frames[0].save(path, "WEBP", save_all=True, append_images=frames[1:], duration=durations,
                   loop=0, quality=80, method=4, minimize_size=True)
    print(f"wrote {path} ({len(frames)} frames, {Path(path).stat().st_size // 1024} KB)")


# ------------------------------------------------------------------ 1. tagline (stop-motion boil)

def tagline():
    frames = []
    for f in range(5):
        g = random.Random(f)
        j = lambda a: a + g.uniform(-1.1, 1.1)
        cv = canvas(300)
        a = rr_sticker("PENETRATION TESTER", "anton", 86, RED, CREAM, j(-2))
        b = strip_text("ACTIVE DIRECTORY + WEB EXPLOITATION", "cour", 40, (243, 197, 205), INK, j(1.6), 4)
        c = tape_text("software engineer", 66, j(-1.5), 9)
        hb.shadowed_paste(cv, a, 110 + g.randint(-3, 3), 14 + g.randint(-3, 3))
        hb.shadowed_paste(cv, b, 110 + a.width - 20, 56 + g.randint(-3, 3), (5, 8, 6, 100))
        hb.shadowed_paste(cv, c, 150, 150 + g.randint(-3, 3), (4, 7, 5, 90))
        sx = 150 + c.width + 40
        s = 40
        for _ in range(4):
            tiles = ransom_line("WRITING AT KAGISOSEC.COM", int(s), 70 + 100 * f)   # new tile styling every frame
            if tiles_width(tiles) <= 1840 - sx:
                break
            s *= (1840 - sx) / tiles_width(tiles) * 0.98
        paste_tiles(cv, tiles, sx, 188)
        tape(cv, 96, 40, -24, 110, 34)
        hb.place(cv, hb.sprite("elemnt"), 1880, 150, 12 + f * 22, h=210, shadow=False)   # the star spins
        frames.append(out_frame(cv))
    return frames, [230] * 5


# ------------------------------------------------------------------ 2. link buttons (wiggle + bob)

def links():
    specs = [("BLOG", RED, CREAM, "orange", 7), ("HACKTHEBOX", BLUE, CREAM, "cat", -5), ("LINKEDIN", YELLOW, INK, "moth", 4)]
    wob, bob = [0, 1.8, 0, -1.8], [0, -9, 0, 7]
    names = ["link-blog", "link-htb", "link-linkedin"]
    per = [[] for _ in specs]
    for f in range(4):
        for i, (txt, bg, fg, art, rot) in enumerate(specs):
            cv = canvas(300)
            st = rr_sticker(txt, "anton", 92, bg, fg, rot + wob[f] * (1 if i % 2 == 0 else -1), 54, 24, 30, 9)
            cx, cy = W / 2 - 90, 160
            hb.shadowed_paste(cv, st, cx - st.width / 2, cy - st.height / 2)
            ax, ay = cx + st.width / 2 - 30, cy - 78 + bob[f]
            if art == "cat":
                hb.place(cv, hb.sprite("cat"), ax - 6, ay + 10, -10, h=170)
            elif art == "orange":
                hb.place(cv, hb.sprite("orange"), ax, ay + 12, 6, w=200, outline=4)
            else:
                hb.place(cv, hb.sprite("moth"), ax, ay + 14, -6, w=200, outline=4)
            hb.draw_text(ImageDraw.Draw(cv), (cx - 78, 284), "CLICK TO OPEN", hb.font("cour", 18), hb.MUTED, 4)
            im = hb.grain(cv, 14)
            x0 = int(W / 2 - 560)
            im = im.crop((x0, 0, x0 + 1120, 300))
            per[i].append(im.resize((900, int(300 * 900 / 1120)), Image.LANCZOS))
    return {n: (fr, [170] * 4) for n, fr in zip(names, per)}


# ------------------------------------------------------------------ 3. streak (calendar pages, count-up)

def cal_sheet(num, label, sub, numcol, rot):
    w, h, pad = 470, 310, 26
    im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in (2, 1):
        d.rectangle([pad + k * 5, pad + k * 5, pad + w + k * 5, pad + h + k * 5], fill=(228, 222, 206, 255), outline=(190, 182, 160, 255))
    d.rectangle([pad, pad, pad + w, pad + h], fill=PAPER + (255,), outline=(190, 182, 160, 255))
    d.rectangle([pad, pad, pad + w, pad + 58], fill=RED + (255,))
    for hx in (pad + w * 0.3, pad + w * 0.7):
        d.ellipse([hx - 11, pad + 18, hx + 11, pad + 40], fill=(20, 20, 20, 255))
    hb.draw_text(d, (pad + w / 2, pad + 44), label, hb.font("cour", 26), CREAM, 5, "m")
    sz = 200 if len(num) < 3 else 170 if len(num) < 5 else 130
    hb.draw_text(d, (pad + w / 2, pad + 58 + sz * 0.98 + 8), num, hb.font("anton", sz), numcol, 0, "m")
    hb.draw_text(d, (pad + w / 2, pad + h - 22), sub, hb.font("cour", 24), (90, 86, 74), 3, "m")
    return im.rotate(rot, Image.BICUBIC, expand=True)


def streak(st):
    items = [("total", "TOTAL CONTRIBUTIONS", f"{fmt(st['since'])} {st['since'].year}  >  NOW", INK, -2.5),
             ("current", "CURRENT STREAK", fmt(st["today"]) if st["current"] == 0 else f"{fmt(st['current_start'])}  >  {fmt(st['current_end'])}", RED, 1.8),
             ("longest", "LONGEST STREAK", f"{fmt(st['longest_start'])}  >  {fmt(st['longest_end'])}", BLUE, -1.4)]
    steps = 12
    frames, durs = [], []
    plan = [(k / steps) for k in range(0, steps + 1)] + [1.0, 1.0, 1.0]
    for fi, t in enumerate(plan):
        ease = 1 - (1 - t) ** 3
        hold = fi > steps
        g = random.Random(fi)
        cv = canvas(440)
        x = 90
        for i, (key, lab, sub, col, rot) in enumerate(items):
            val = int(round(st[key] * ease))
            r = rot + (g.uniform(-0.45, 0.45) if hold else 0)
            s = cal_sheet(f"{val:,}".replace(",", ""), lab, sub, col, r)
            hb.shadowed_paste(cv, s, x, 40, (7, 10, 9, 110))
            tape(cv, x + 250, 50, [-6, 4, -3][i], 120, 36)
            x += s.width + 40
        hb.place(cv, hb.sprite("bee"), 1840, 130 + (8 if hold and fi % 2 else 0), 14, h=190, shadow=False)
        hb.place(cv, hb.sprite("kingf"), 1860, 340, -6, h=160, shadow=False)
        frames.append(out_frame(cv))
        durs.append(60 if not hold else 700)
    durs[0] = 250
    return frames, durs


# ------------------------------------------------------------------ 4. graph (the heron eats the dots)

def graph(st, today, days):
    start, grid = week_grid(today, days)
    cols, rows, cell, x0, y0 = len(grid), 7, 31, 150, 150
    heron = hb.fit(hb.sprite("heron"), h=330)                           # already faces right: walks left to right
    frames, durs = [], []
    walk = list(range(0, cols + 2, 2))
    plan = [(c, False) for c in walk] + [(cols + 2, False)] * 1 + [(-1, True)]
    for fi, (eat, final) in enumerate(plan):
        cv = canvas(520)
        card = Image.new("RGBA", (1830, 470), PAPER + (255,))
        hb.shadowed_paste(cv, card, 85, 32, (6, 9, 8, 110))
        d = ImageDraw.Draw(cv, "RGBA")
        for c in range(cols):
            for r in range(rows):
                v = grid[c][r]
                if v is None:
                    continue
                cx, cy = x0 + c * cell, y0 + r * cell
                if c < eat:
                    d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=(150, 140, 118, 120))
                    continue
                rad = 3 if v == 0 else 6 if v <= 1 else 9 if v <= 3 else 12 if v <= 6 else 15
                col = RED if v >= 7 else INK if v >= 2 else (90, 86, 74)
                d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=col + ((255,) if v else (110,)))
        f = hb.font("cour", 20)
        seen = set()
        for c in range(cols):
            dd = start + dt.timedelta(weeks=c)
            if dd.month not in seen and dd.day <= 7:
                seen.add(dd.month)
                hb.draw_text(d, (x0 + c * cell - 14, 104), dd.strftime("%b").upper(), f, hb.MUTED, 3)
        for r, lab in ((1, "MON"), (3, "WED"), (5, "FRI")):
            hb.draw_text(d, (30, y0 + r * cell + 7), lab, f, hb.MUTED, 3)
        if 0 <= eat <= cols + 1:
            bobv = -7 if (fi % 2) else 0
            hx = x0 + min(eat, cols) * cell - 20
            im = heron.rotate(2.5 if fi % 2 else -2.5, Image.BICUBIC, expand=True)
            cv.paste(im, (int(hx - im.width / 2), int(y0 + 3 * cell - 8 - im.height / 2 + bobv)), im)
        tape(cv, 300, 52, -4, 190, 40)
        hb.draw_text(d, (216, 66), f"{st['total']} CONTRIBUTIONS", hb.font("marker", 38), INK, 0)
        hb.draw_text(d, (1420, 66), "LEGEND:", hb.font("cour", 20), hb.MUTED, 3)
        for i, (rad, col) in enumerate(((6, (90, 86, 74)), (10, INK), (14, RED))):
            d.ellipse([1560 + i * 50 - rad, 58 - rad, 1560 + i * 50 + rad, 58 + rad], fill=col + (255,))
        hb.draw_text(d, (1740, 66), "LESS  >  MORE", hb.font("cour", 20), hb.MUTED, 3)
        frames.append(out_frame(cv))
        durs.append(1700 if final else 1300 if eat == cols + 2 else 75)
    return frames, durs


# ------------------------------------------------------------------ cli

def main():
    argv = sys.argv[1:]
    over = {}
    if argv and argv[0] == "--stats":
        over, argv = json.loads(argv[1]), argv[2:]
    login, outdir = argv[0], Path(argv[1])
    fallback = argv[2].rstrip("/") if len(argv) > 2 else None
    outdir.mkdir(parents=True, exist_ok=True)
    try:
        created, today, days = contributions(login)
        st = streaks(created, today, days)
        for k, v in over.items():
            st[k] = v
        if st["longest_start"] is None:
            st["longest_start"] = st["longest_end"] = today
        pieces = {"tagline.webp": tagline(), **{f"{n}.webp": v for n, v in links().items()},
                  "streak.webp": streak(st), "graph.webp": graph(st, today, days)}
        for name, (fr, du) in pieces.items():
            save_webp(fr, du, outdir / name)
    except Exception as e:  # keep the last good art rather than publish nothing
        print(f"readme art failed ({e!r}); keeping previous files", file=sys.stderr)
        if fallback:
            for name in FILES:
                try:
                    req = urllib.request.Request(f"{fallback}/{name}", headers=UA)
                    (outdir / name).write_bytes(urllib.request.urlopen(req, timeout=25).read())
                    print("restored", name)
                except Exception as e2:
                    print(f"no previous {name} ({e2})", file=sys.stderr)


if __name__ == "__main__":
    main()
