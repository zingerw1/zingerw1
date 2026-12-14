#!/usr/bin/env python3
"""Compose the profile's full-width Hack The Box collage banner.

    python3 scripts/htb_banner.py <htb_user_id> <out_dir> [fallback_base_url]
    python3 scripts/htb_banner.py --data '{"name":"x","ranking":12,"machines":[1,566],...}' <out_dir>

Pulls live numbers from HTB's public profile API (no token), lays the collage
out around them and writes htb-banner.jpg. Every number-driven element
(the username, the rank, the three stat rows) re-fits itself to its length, so
the banner holds together for a rank of #7 or #123456 and for 0 or 1000+ solves.
Collage pieces are deterministic: unchanged characters keep the same style from
one run to the next, so only what actually changed will visibly change.

If HTB can't be reached, the previously published banner is kept.
Needs: pillow, numpy.
"""
import json
import math
import os
import random
import sys
import urllib.request
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CUT, FONTS = ROOT / "assets" / "cut", ROOT / "assets" / "fonts"
API = "https://labs.hackthebox.com/api"
UA = {"User-Agent": "Mozilla/5.0 (htb-banner; github profile)", "Accept": "application/json"}

W, H = 2000, 560
NEWS, INK = (228, 222, 206), (13, 13, 13)
RED, BLUE, YELLOW, PINK, CREAM = (226, 59, 46), (44, 90, 166), (241, 213, 70), (242, 111, 176), (246, 242, 228)
MUTED = (90, 86, 74)

NUM_X, NUM_BASE, NUM_SIZE, NUM_MAXW = 510, 505, 330, 690   # rank block
ROW_X, ROW_Y, ROW_GAP, ROW_MAXW = 1210, 218, 104, 730       # stat rows
NAME_X, NAME_MAXROW = 520, 530                              # username stickers


# ------------------------------------------------------------------ data

def _get(path):
    req = urllib.request.Request(API + path, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def collect(uid):
    p = _get(f"/v4/profile/{uid}")["profile"]
    mac = _get(f"/v4/profile/progress/machines/{uid}")["profile"]
    chal = _get(f"/v4/profile/progress/challenges/{uid}")["profile"]
    sher = _get(f"/v4/profile/progress/sherlocks/{uid}")["profile"]
    return {
        "name": p["name"],
        "ranking": p.get("ranking"),
        "country": p.get("country_name"),
        # HTB only exposes country rank behind a login, so it is a setting (repo variable HTB_COUNTRY_RANK)
        "country_rank": os.environ.get("HTB_COUNTRY_RANK") or None,
        "machines": [mac["machine_owns"]["solved"], mac["machine_owns"]["total"]],
        "challenges": [chal["challenge_owns"]["solved"], chal["challenge_owns"]["total"]],
        "sherlocks": [sher["challenge_owns"]["solved"], sher["challenge_owns"]["total"]],
    }


# ------------------------------------------------------------------ drawing helpers

_fc = {}


def font(name, size):
    key = (name, int(size))
    if key not in _fc:
        fn = {"anton": "Anton-Regular", "cour": "CourierPrime-Bold", "marker": "PermanentMarker-Regular"}[name]
        _fc[key] = ImageFont.truetype(str(FONTS / f"{fn}.ttf"), int(size))
    return _fc[key]


def sprite(k):
    return Image.open(CUT / f"{k}.png").convert("RGBA")


def fit(im, w=None, h=None):
    if w:
        h = int(im.height * w / im.width)
    else:
        w = int(im.width * h / im.height)
    return im.resize((int(w), int(h)), Image.LANCZOS)


def dilate(alpha, px):
    return alpha.filter(ImageFilter.GaussianBlur(px)).point(lambda v: 255 if v > 6 else 0).filter(ImageFilter.GaussianBlur(0.8))


def tw(s, f, track=0):
    return sum(f.getlength(c) + track for c in s) - (track if s else 0)


def draw_text(d, xy, s, f, fill, track=0, anchor="l"):
    x, y = xy
    w = tw(s, f, track)
    if anchor == "m":
        x -= w / 2
    if anchor == "r":
        x -= w
    for c in s:
        d.text((x, y), c, font=f, fill=fill, anchor="ls")
        x += f.getlength(c) + track
    return w


def rough_mask(mask, amt=2.4, seed=1):
    g = np.random.RandomState(seed)
    m = np.array(mask.filter(ImageFilter.GaussianBlur(amt))).astype(float)
    n = g.normal(0, 1, m.shape)
    n = np.array(Image.fromarray(((n * 40) + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6))).astype(float) - 128
    return Image.fromarray((((m + n * 2.2) > 128).astype(np.uint8) * 255), "L")


def shadowed_paste(cv, im, x, y, sh=(6, 9, 6, 110)):
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(sh[2]))
    s = Image.new("RGBA", im.size, (0, 0, 0, 0))
    s.putalpha(a.point(lambda v: v * sh[3] // 255))
    cv.paste(s, (int(x + sh[0]), int(y + sh[1])), s)
    cv.paste(im, (int(x), int(y)), im)


def place(cv, im, cx, cy, rot=0, w=None, h=None, outline=0, ocolor=(255, 255, 255), shadow=True, sh=(10, 14, 12, 120)):
    im = fit(im, w, h)
    if outline:
        pad = outline * 3
        big = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        big.paste(im, (pad, pad), im)
        base = Image.new("RGBA", big.size, ocolor + (0,))
        base.putalpha(dilate(big.getchannel("A"), outline))
        base.alpha_composite(big)
        im = base
    if rot:
        im = im.rotate(rot, Image.BICUBIC, expand=True)
    x, y = int(cx - im.width / 2), int(cy - im.height / 2)
    if shadow:
        shadowed_paste(cv, im, x, y, sh)
    else:
        cv.paste(im, (x, y), im)


def grain(im, amt=14, op=0.55, seed=2):
    g = np.random.RandomState(seed)
    a = np.array(im.convert("RGB")).astype(float)
    n = g.normal(0, amt, a.shape[:2])[:, :, None]
    return Image.fromarray(np.clip(a + n * op, 0, 255).astype(np.uint8), "RGB")


def _seed(*parts):
    return zlib.crc32("|".join(map(str, parts)).encode())


# ------------------------------------------------------------------ background: newsprint with ghost pentest chatter

def newsprint(cv):
    d = ImageDraw.Draw(cv, "RGBA")
    f = font("cour", 21)
    words = "rooted shell payload privesc kerberos nmap foothold enum pivot hash crack flag user root sudo cron smb ldap winrm dump".split()
    rng = random.Random(12)
    y = 22
    while y < H:
        line, x = "", 10
        while x < W:
            w = rng.choice(words) + " "
            line += w
            x += f.getlength(w)
        d.text((10, y), line, font=f, fill=(150, 140, 118, 78), anchor="ls")
        y += 30
    for _ in range(6):  # a few marker underlines
        x, yy = rng.randint(100, W - 400), rng.randint(40, H - 40)
        d.line([(x, yy), (x + rng.randint(120, 320), yy + rng.randint(-6, 6))], fill=RED + (110,), width=5)


# ------------------------------------------------------------------ username: sticker-bomb letters

def glyph_mask(ch, fam, size, pad=26):
    f = font(fam, size)
    w = int(f.getlength(ch)) + pad * 2
    h = int(size * 1.4) + pad * 2
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).text((pad, pad + size * 1.05), ch, font=f, fill=255, anchor="ls")
    bb = m.getbbox()
    return m.crop(bb) if bb else None


def with_edge(body, mask, outline):
    """Wrap an RGBA body in a white die-cut edge with a soft shadow."""
    pad = outline * 3
    canvas = Image.new("RGBA", (body.width + pad * 2, body.height + pad * 2), (0, 0, 0, 0))
    m = Image.new("L", canvas.size, 0)
    m.paste(mask, (pad, pad))
    o = dilate(m, outline)
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sh.putalpha(o.filter(ImageFilter.GaussianBlur(5)).point(lambda v: v * 120 // 255))
    canvas.alpha_composite(sh, (4, 6))
    e = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
    e.putalpha(o)
    canvas.alpha_composite(e)
    canvas.alpha_composite(body, (pad, pad))
    return canvas


def _letter(r, i, ch, sz):
    fams = ["anton", "marker", "cour", "anton"]
    cols = [RED, BLUE, INK, YELLOW, PINK, RED]
    g = random.Random(_seed("name", r, i, ch))
    fam = fams[g.randrange(4)]
    c = cols[g.randrange(len(cols))]
    m = glyph_mask(ch, fam, max(20, int(sz * g.uniform(0.9, 1.08))))
    if m is None:
        return None
    body = Image.new("RGBA", m.size, c + (255,))
    body.putalpha(m)
    if c in (YELLOW, PINK):  # light colours get an ink rim so they read on white
        rim = Image.new("RGBA", m.size, INK + (255,))
        rim.putalpha(dilate(m, 2))
        body = Image.alpha_composite(rim, body)
    st = with_edge(body, m, 7).rotate(g.uniform(-11, 11), Image.BICUBIC, expand=True)
    return st, g.randint(-8, 8)


def name_stickers(cv, name):
    """Username as die-cut sticker letters in two rows; shrinks to fit any length."""
    name = name.upper()
    n = 1 if len(name) < 7 else 2 if len(name) <= 16 else 3
    cut = [round(len(name) * k / n) for k in range(n + 1)]
    rows = [name[cut[k]:cut[k + 1]] for k in range(n)]
    ys = {1: (104,), 2: (62, 150), 3: (34, 102, 170)}[n]
    base = {1: 132, 2: 112, 3: 84}[n]
    for r, row in enumerate(rows):
        s = base
        for _ in range(4):
            tiles = [t for t in (_letter(r, i, ch, int(s)) for i, ch in enumerate(row)) if t]
            total = sum(t.width * 0.80 for t, _ in tiles)
            if total <= NAME_MAXROW or s <= 30:
                break
            s *= NAME_MAXROW / total * 0.98
        cx = NAME_X + r * 52
        for t, jit in tiles:
            cv.paste(t, (int(cx), int(ys[r] - t.height / 2 + jit)), t)
            cx += t.width * 0.80
        # a space (or nothing) between words is simply absent; sticker-bomb overlaps anyway


LIME = (159, 239, 0)


def _cube(s):
    """Small hand-drawn isometric cube (original glyph, not the HTB logo)."""
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = s / 2
    for p in ([(c, s * .06), (s * .92, s * .28), (c, s * .5), (s * .08, s * .28)],
              [(s * .08, s * .34), (c - 3, s * .56), (c - 3, s * .96), (s * .08, s * .74)],
              [(s * .92, s * .34), (c + 3, s * .56), (c + 3, s * .96), (s * .92, s * .74)]):
        d.polygon(p, fill=(255, 255, 255), outline=INK)
    return im


def hackthebox_badge(cv):
    """Lime die-cut sticker that says, plainly, these are Hack The Box stats."""
    bw, bh = 262, 78   # small and kept above the red block so the swan stays the hero
    b = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], 14, fill=LIME, outline=INK, width=3)
    b.alpha_composite(_cube(50), (12, 14))
    d.text((74, 41), "HACK THE BOX", font=font("anton", 32), fill=INK, anchor="ls")
    d.text((76, 65), "PROFILE  STATS", font=font("cour", 16), fill=INK, anchor="ls")
    st = with_edge(b, b.getchannel("A"), 5).rotate(-2, Image.BICUBIC, expand=True)
    shadowed_paste(cv, st, 108, 8, (4, 6, 4, 110))


def tag(cv, s, cx, y, size=24):
    """Paper tag stuck under a number, centred on cx."""
    f, track, pad = font("cour", size), 5, (20, 8)
    w, h = int(tw(s, f, track) + pad[0] * 2), size + pad[1] * 2
    t = Image.new("RGBA", (w, h), CREAM + (255,))
    draw_text(ImageDraw.Draw(t), (pad[0], h - pad[1] - size * 0.22), s, f, INK, track)
    t.putalpha(rough_mask(t.getchannel("A"), 1.2, 7))
    t = t.rotate(-1.5, Image.BICUBIC, expand=True)
    shadowed_paste(cv, t, int(cx - t.width / 2), y, (4, 6, 4, 110))


RANK_CX = 855   # centre of the free zone between the swan block and the stat rows


def starburst(cv, cx=RANK_CX, cy=365, n=22):
    """Flat yellow printed starburst that sits behind the rank number (drawn before the other pieces)."""
    pts = []
    for i in range(n * 2):
        r = 235 if i % 2 == 0 else 165
        a = math.pi * i / n - math.pi / 2 + 0.05
        pts.append((r * 1.25 * math.cos(a) + 400, r * 0.95 * math.sin(a) + 280))
    layer = Image.new("RGBA", (800, 560), (0, 0, 0, 0))
    ImageDraw.Draw(layer).polygon(pts, fill=YELLOW)
    layer.putalpha(rough_mask(layer.getchannel("A"), 1.5, 4))
    cv.alpha_composite(layer, (int(cx - 400), int(cy - 280)))


def rank_block(cv, d):
    """One big rank: country rank when it is known, otherwise the global rank, centred on the starburst."""
    cr, country = d.get("country_rank"), (d.get("country") or "").upper()
    num, label = (str(cr), f"{country} RANK") if cr and country else (str(d["ranking"]) if d.get("ranking") else "?", "GLOBAL RANK")
    size, maxw = 310, 400
    f = font("anton", size)
    width = min(f.getlength("#") + size * 0.03 + tw(num, f), maxw)
    cx = big_number(cv, num, RANK_CX - width / 2, 474, size, maxw)
    tag(cv, label, cx, 488, 34)   # large enough to read, and clear of the bottom edge


def label(cv, x, y, s, size, col, track=4):
    draw_text(ImageDraw.Draw(cv), (x, y), s, font("cour", size), col, track)


# ------------------------------------------------------------------ number-driven parts (auto-fit)

def big_number(cv, rank, x, base, size, maxw):
    """Rank in sticker type. Shrinks to fit maxw, so '#7' and '#123456' both sit properly."""
    num = str(rank) if rank else "?"
    f = font("anton", size)
    width = f.getlength("#") + size * 0.03 + tw(num, f)
    if width > maxw:
        size = size * maxw / width
        f = font("anton", size)
    mh = Image.new("L", cv.size, 0)
    mn = Image.new("L", cv.size, 0)
    hw = draw_text(ImageDraw.Draw(mh), (x, base), "#", f, 255)
    draw_text(ImageDraw.Draw(mn), (x + hw + size * 0.03, base), num, f, 255)
    mh, mn = rough_mask(mh, 2.4, 3), rough_mask(mn, 2.4, 5)
    o = dilate(ImageChops.lighter(mh, mn), 14)
    sl = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    sl.putalpha(o.filter(ImageFilter.GaussianBlur(10)).point(lambda v: v * 110 // 255))
    cv.paste(sl, (10, 14), sl)
    ol = Image.new("RGBA", cv.size, (255, 255, 255, 255))
    ol.putalpha(o)
    cv.alpha_composite(ol)
    for m, c in ((mh, RED), (mn, INK)):
        l = Image.new("RGBA", cv.size, c + (255,))
        l.putalpha(m)
        cv.alpha_composite(l)
    return x + (f.getlength("#") + size * 0.03 + tw(num, f)) / 2   # horizontal centre of the number


def _row_tiles(r, num, word, size):
    """Ransom-note tiles for '<num> <WORD>'. Styling is seeded per (row, position, char)."""
    bgs = [(CREAM, INK), (RED, CREAM), (BLUE, CREAM), (YELLOW, INK), (PINK, INK), ((252, 252, 248), RED)]
    out = []
    for pi, (part, big) in enumerate(((num, 1.75), (word, 1.0))):
        fonts = [font("anton", size * big * 1.05), font("cour", size * big), font("marker", size * big * 0.95)]
        for ci, ch in enumerate(part):
            g = random.Random(_seed(r, pi, ci, ch))
            bg, fg = bgs[g.randrange(len(bgs))]
            f = fonts[g.randrange(3)]
            sz = int(size * big)
            wd = int(f.getlength(ch) + 16)
            t = Image.new("RGBA", (wd, sz + 12), bg + (255,))
            d = ImageDraw.Draw(t)
            d.rectangle([0, 0, wd - 1, sz + 11], outline=(20, 20, 20), width=1)
            d.text((wd / 2, sz + 2), ch, font=f, fill=fg, anchor="ms")
            t = t.rotate(g.uniform(-8, 8), Image.BICUBIC, expand=True)
            out.append((t, g.randint(-6, 6), 3))
        out.append((None, 0, 18))  # word gap
    return out


def stat_rows(cv, rows, x, y, gap, maxw, size=40):
    for r, (num, word, tot) in enumerate(rows):
        ftot = font("cour", 28)
        s = size
        for _ in range(4):  # shrink until the row (tiles + total tag) fits
            tiles = _row_tiles(r, num, word, int(s))
            width = sum((t.width if t else 0) + pad for t, _, pad in tiles) + ftot.getlength(tot) + 30
            if width <= maxw:
                break
            s *= maxw / width * 0.98
        cx = x + (r % 2) * 20
        mh = max(t.height for t, _, _ in tiles if t)
        for t, jit, pad in tiles:
            if t:  # centre every tile on the row so the big numbers and the words share a middle line
                shadowed_paste(cv, t, cx, y + r * gap + (mh - t.height) // 2 + jit, (3, 5, 3, 100))
                cx += t.width
            cx += pad
        tx, ty = cx + 4, y + r * gap + mh // 2 + 14
        d = ImageDraw.Draw(cv)
        d.rectangle([tx - 6, ty - 28, tx + ftot.getlength(tot) + 8, ty + 8], fill=CREAM)
        d.text((tx, ty), tot, font=ftot, fill=INK, anchor="ls")


# ------------------------------------------------------------------ composition

def render(d):
    cv = Image.new("RGBA", (W, H), NEWS + (255,))
    newsprint(cv)
    starburst(cv)
    ImageDraw.Draw(cv).rectangle([110, 104, 420, 504], fill=RED)       # red block behind the swan
    place(cv, sprite("swan"), 250, 296, -2, w=330, shadow=False)
    place(cv, sprite("elemnt"), 1130, 100, -10, h=190, shadow=False)
    place(cv, sprite("orange"), 1430, 112, 3, w=380, outline=5)
    place(cv, sprite("bats"), 1880, 285, 3, h=530, outline=4, ocolor=CREAM, sh=(10, 14, 14, 160))
    rows = [(str(d[k][0]), w, f"/ {d[k][1]}") for k, w in
            (("machines", "MACHINES"), ("challenges", "CHALLENGES"), ("sherlocks", "SHERLOCKS"))]
    stat_rows(cv, rows, ROW_X, ROW_Y, ROW_GAP, ROW_MAXW)
    name_stickers(cv, d["name"])
    rank_block(cv, d)
    hackthebox_badge(cv)
    return grain(cv, 14)


def save(im, path):
    im.convert("RGB").save(path, "JPEG", quality=90, optimize=True, subsampling=0)


# ------------------------------------------------------------------ cli

def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "--data":
        data, outdir, fallback = json.loads(argv[1]), argv[2], None
    else:
        uid, outdir = argv[0], argv[1]
        fallback = argv[2].rstrip("/") if len(argv) > 2 else None
        data = None
        try:
            data = collect(uid)
        except Exception as e:  # keep the last good banner rather than publish nothing
            print(f"HTB fetch failed ({e}); keeping previous banner", file=sys.stderr)
    out = Path(outdir) / "htb-banner.jpg"
    if data:
        save(render(data), out)
        print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
    elif fallback:
        try:
            req = urllib.request.Request(f"{fallback}/htb-banner.jpg", headers=UA)
            out.write_bytes(urllib.request.urlopen(req, timeout=20).read())
            print("restored previous banner")
        except Exception as e:
            print(f"no previous banner available ({e})", file=sys.stderr)


if __name__ == "__main__":
    main()
