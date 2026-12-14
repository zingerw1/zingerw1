#!/usr/bin/env python3
"""Build the typing tagline as a self-contained SVG (font embedded, no external service).

    python3 scripts/tagline_svg.py <font.ttf> <out.svg>

The service behind readme-typing-svg only knows Google Fonts, so this draws the
same typed-then-erased effect itself with SMIL, using any TTF. Only the glyphs
the lines need are embedded (fontTools subset), keeping the file small.
Needs: pillow, fonttools.
"""
import base64
import io
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import ImageFont

LINES = [
    "Penetration Tester",
    "Active Directory & Web Exploitation",
    "Software Engineer",
    "Writing at kagisosec.com",
]
COLOR, SIZE, W, H = "#E23B2E", 28, 640, 54
TYPE, HOLD, ERASE, GAP = 0.09, 1.6, 0.035, 0.35   # seconds: per char typed, hold, per char erased, pause


def subset_b64(path, text):
    opts = subset.Options()
    opts.layout_features = []
    opts.notdef_outline = True
    font = TTFont(path)
    sub = subset.Subsetter(opts)
    sub.populate(text=text + " ")
    sub.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def build(font_path):
    pil = ImageFont.truetype(font_path, SIZE)
    plan, t = [], 0.0
    for s in LINES:
        n = len(s)
        start = t
        t += n * TYPE + HOLD + n * ERASE + GAP
        plan.append((s, start, n))
    total = t

    def keyed(vals_by_time):
        kt = [round(min(tm / total, 1.0), 5) for tm, _ in vals_by_time]
        kt[0] = 0.0
        for i in range(1, len(kt)):  # keyTimes must be strictly non-decreasing
            kt[i] = max(kt[i], kt[i - 1])
        return ";".join(f"{k:g}" for k in kt), ";".join(str(v) for _, v in vals_by_time)

    parts = []
    for i, (s, start, n) in enumerate(plan):
        wtext = pil.getlength(s)
        x0 = round((W - wtext) / 2, 2)
        pre = [pil.getlength(s[:k]) for k in range(n + 1)]
        ev = [(0.0, 0)]
        for k in range(1, n + 1):
            ev.append((start + k * TYPE, round(pre[k], 2)))
        hold_end = start + n * TYPE + HOLD
        for k in range(n - 1, -1, -1):
            ev.append((hold_end + (n - k) * ERASE, round(pre[k], 2)))
        ev.append((start + n * TYPE + HOLD + n * ERASE + 0.001, 0))
        kt, wv = keyed(ev)
        cx_vals = ";".join(str(round(x0 + float(v), 2)) for v in wv.split(";"))
        win = [(0.0, 0), (start, 1), (ev[-1][0], 0)]
        wkt, wvv = keyed(win)
        parts.append(f'''
  <clipPath id="c{i}"><rect x="{x0}" y="0" height="{H}" width="0">
    <animate attributeName="width" dur="{total:.3f}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{kt}" values="{wv}"/>
  </rect></clipPath>
  <text x="{x0}" y="{H * 0.7:.1f}" clip-path="url(#c{i})">{s.replace("&", "&amp;")}</text>
  <g opacity="0">
    <animate attributeName="opacity" dur="{total:.3f}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{wkt}" values="{wvv}"/>
    <rect y="{H * 0.7 - SIZE * 0.78:.1f}" width="{SIZE * 0.5:.1f}" height="{SIZE * 0.95:.1f}" fill="{COLOR}" x="{x0}">
      <animate attributeName="x" dur="{total:.3f}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{kt}" values="{cx_vals}"/>
      <animate attributeName="fill-opacity" dur="0.9s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;0.55" values="1;0"/>
    </rect>
  </g>''')
    b64 = subset_b64(font_path, "".join(LINES))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <title>{" · ".join(LINES).replace("&", "&amp;")}</title>
  <style>
    @font-face {{ font-family: "Tag"; src: url(data:font/ttf;base64,{b64}) format("truetype"); }}
    text {{ font-family: "Tag", monospace; font-size: {SIZE}px; fill: {COLOR}; }}
  </style>{"".join(parts)}
</svg>
'''


if __name__ == "__main__":
    open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(build(sys.argv[1]))
    print("wrote", sys.argv[2])
