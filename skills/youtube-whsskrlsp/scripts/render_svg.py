#!/usr/bin/env python3
"""SVG 명세(JSON) -> SVG 문자열. Claude는 명세만 쓰고 그림은 이 스크립트가 그린다.

지원 유형 (references/svg_rules.md 참고)
  flow       단계/과정        {"type":"flow","steps":[...],"loop":{"from":3,"to":0,"label":"..."}}
  compare    둘 이상 비교      {"type":"compare","columns":["A","B"],"rows":[{"label":"..","values":["..",".."]}]}
  hierarchy  계층/분류        {"type":"hierarchy","root":"..","children":[{"label":"..","children":["..",".."]}]}
  cycle      순환            {"type":"cycle","center":"..","steps":[...]}
  timeline   시간 흐름        {"type":"timeline","events":[{"time":"..","label":"..","note":".."}]}
  bars       수치 비교        {"type":"bars","unit":"%","items":[{"label":"..","value":3}],"highlight":0}
공통 필드: "title"(필수), "desc"(선택)

단독 실행: python3 render_svg.py spec.json  -> SVG를 표준 출력으로
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import json
import math
import sys
from xml.sax.saxutils import escape

W = 640
FONT = 14


def text_w(s, size=FONT):
    """대략적인 글자 폭(px). 한글/한자는 1em, 그 외 0.56em."""
    w = 0.0
    for ch in s:
        o = ord(ch)
        w += size * (1.0 if (0xAC00 <= o <= 0xD7A3 or 0x3040 <= o <= 0x9FFF) else 0.56)
    return w


def wrap(s, max_w, size=FONT, max_lines=3):
    s = str(s).strip()
    words, lines, cur = s.split(" "), [], ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if text_w(cand, size) <= max_w:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = wd
        while text_w(cur, size) > max_w:  # 공백 없이 긴 단어는 글자 단위로 자른다
            i = len(cur)
            while i > 1 and text_w(cur[:i], size) > max_w:
                i -= 1
            lines.append(cur[:i])
            cur = cur[i:]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and text_w(last + "…", size) > max_w:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines or [""]


def tlines(x, y, lines, cls="sv-text", anchor="middle", size=FONT, lh=1.3):
    """여러 줄 텍스트. y는 블록의 세로 중앙."""
    n = len(lines)
    y0 = y - (n - 1) * size * lh / 2 + size * 0.35
    spans = "".join(
        f'<tspan x="{x:.0f}" y="{y0 + i * size * lh:.0f}">{escape(l)}</tspan>' for i, l in enumerate(lines))
    return f'<text class="{cls}" text-anchor="{anchor}">{spans}</text>'


def box(x, y, w, h, cls="sv-box", r=10):
    return f'<rect class="{cls}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{r}"/>'


def arrow_defs(uid):
    return (f'<defs><marker id="ar-{uid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path class="sv-arrow" d="M0 0 L10 5 L0 10 z"/></marker></defs>')


def wrap_svg(spec, h, body, uid):
    title = escape(spec.get("title", "그림"))
    desc = escape(spec.get("desc", spec.get("title", "")))
    return (f'<svg viewBox="0 0 {W} {h:.0f}" xmlns="http://www.w3.org/2000/svg" role="img">'
            f'<title>{title}</title><desc>{desc}</desc>{arrow_defs(uid)}{body}</svg>')


# ---------------- 유형별 ----------------

def flow(spec, uid):
    steps = spec["steps"][:6]
    n = len(steps)
    gap = 34
    bw = (W - 40 - gap * (n - 1)) / n
    lines = [wrap(s, bw - 16, max_lines=3) for s in steps]
    bh = max(54, max(len(l) for l in lines) * FONT * 1.3 + 22)
    top = 44 if spec.get("loop") else 24
    out = []
    for i, l in enumerate(lines):
        x = 20 + i * (bw + gap)
        cls = "sv-accent" if i == 0 else ("sv-good" if i == n - 1 else "sv-box")
        out.append(box(x, top, bw, bh, cls))
        out.append(tlines(x + bw / 2, top + bh / 2, l, "sv-head" if len(l) == 1 else "sv-text"))
        if i < n - 1:
            out.append(f'<line class="sv-line" marker-end="url(#ar-{uid})" x1="{x + bw + 2:.0f}" y1="{top + bh / 2:.0f}" '
                       f'x2="{x + bw + gap - 3:.0f}" y2="{top + bh / 2:.0f}"/>')
    h = top + bh + 24
    lp = spec.get("loop")
    if lp:
        a, b = int(lp.get("from", n - 1)), int(lp.get("to", 0))
        xa = 20 + a * (bw + gap) + bw / 2
        xb = 20 + b * (bw + gap) + bw / 2
        yb = top + bh
        depth = 62
        out.append(f'<path class="sv-acc-line" stroke-dasharray="6 5" marker-end="url(#ar-{uid})" '
                   f'd="M{xa:.0f} {yb + 2:.0f} C {xa:.0f} {yb + depth:.0f}, {xb:.0f} {yb + depth:.0f}, {xb:.0f} {yb + 4:.0f}"/>')
        if lp.get("label"):
            out.append(tlines((xa + xb) / 2, yb + depth - 4, wrap(lp["label"], 300, max_lines=1)))
        h = yb + depth + 20
    if spec.get("note"):
        out.append(tlines(W / 2, 22, wrap(spec["note"], W - 40, 12, 1), "sv-muted", size=12))
    return wrap_svg(spec, h, "".join(out), uid)


def compare(spec, uid):
    cols = spec["columns"][:3]
    rows = spec.get("rows", [])[:6]
    has_label = any(r.get("label") for r in rows)
    lw = 120 if has_label else 0
    cw = (W - 40 - lw - 12 * len(cols)) / len(cols)
    out, y = [], 16
    hh = 40
    for j, c in enumerate(cols):
        x = 20 + lw + 12 * (j + 1) + j * cw - 6
        out.append(box(x, y, cw, hh, "sv-accent" if j == 0 else "sv-good", 8))
        out.append(tlines(x + cw / 2, y + hh / 2, wrap(c, cw - 12, 15, 1), "sv-head", size=15))
    y += hh + 10
    for r in rows:
        cells = [wrap(v, cw - 20, max_lines=3) for v in r.get("values", [])[:len(cols)]]
        lab = wrap(r.get("label", ""), lw - 12, 13, 3) if has_label else []
        rh = max(40, max([len(c) for c in cells] + [len(lab)]) * FONT * 1.3 + 16)
        out.append(f'<line class="sv-line" stroke-dasharray="3 4" x1="20" y1="{y - 5:.0f}" x2="{W - 20}" y2="{y - 5:.0f}"/>')
        if has_label:
            out.append(tlines(20, y + rh / 2, lab, "sv-muted", "start", 13))
        for j, c in enumerate(cells):
            x = 20 + lw + 12 * (j + 1) + j * cw - 6
            out.append(box(x, y, cw, rh, "sv-box", 8))
            out.append(tlines(x + cw / 2, y + rh / 2, c))
        y += rh + 10
    return wrap_svg(spec, y + 6, "".join(out), uid)


def hierarchy(spec, uid):
    kids = spec.get("children", [])[:5]
    n = max(1, len(kids))
    out = []
    rw, rh = 220, 46
    out.append(box(W / 2 - rw / 2, 16, rw, rh, "sv-accent"))
    out.append(tlines(W / 2, 16 + rh / 2, wrap(spec.get("root", ""), rw - 16, 15, 2), "sv-head", size=15))
    cw = (W - 40 - 14 * (n - 1)) / n
    y1 = 16 + rh + 44
    max_y = y1
    for i, k in enumerate(kids):
        k = k if isinstance(k, dict) else {"label": k}
        x = 20 + i * (cw + 14)
        cx = x + cw / 2
        out.append(f'<path class="sv-line" d="M{W / 2:.0f} {16 + rh:.0f} C {W / 2:.0f} {y1 - 18:.0f}, {cx:.0f} {16 + rh + 18:.0f}, {cx:.0f} {y1 - 2:.0f}"/>')
        lab = wrap(k.get("label", ""), cw - 14, max_lines=2)
        kh = max(44, len(lab) * FONT * 1.3 + 18)
        out.append(box(x, y1, cw, kh, "sv-box"))
        out.append(tlines(cx, y1 + kh / 2, lab, "sv-head" if len(lab) == 1 else "sv-text"))
        yy = y1 + kh + 10
        for g in k.get("children", [])[:5]:
            gl = wrap(g, cw - 22, 13, 2)
            gh = len(gl) * 13 * 1.3 + 12
            out.append(f'<line class="sv-line" x1="{x + 8:.0f}" y1="{yy - 10:.0f}" x2="{x + 8:.0f}" y2="{yy + gh / 2:.0f}"/>')
            out.append(f'<line class="sv-line" x1="{x + 8:.0f}" y1="{yy + gh / 2:.0f}" x2="{x + 16:.0f}" y2="{yy + gh / 2:.0f}"/>')
            out.append(tlines(x + 20, yy + gh / 2, gl, "sv-text", "start", 13))
            yy += gh + 4
        max_y = max(max_y, yy)
    return wrap_svg(spec, max_y + 12, "".join(out), uid)


def cycle(spec, uid):
    steps = spec["steps"][:6]
    n = len(steps)
    cx, cy, R = W / 2, 190, 128
    bw, bh = 150, 52
    out = []
    pts = [(cx + R * 1.25 * math.cos(-math.pi / 2 + 2 * math.pi * i / n),
            cy + R * math.sin(-math.pi / 2 + 2 * math.pi * i / n)) for i in range(n)]
    def ang(i):
        return -math.pi / 2 + 2 * math.pi * i / n

    def pos(a):
        return cx + R * 1.25 * math.cos(a), cy + R * math.sin(a)

    def outside(a, k):  # 각도 a의 점이 k번째 상자 밖(여백 8px)인지
        x, y = pos(a)
        px, py = pts[k]
        return abs(x - px) > bw / 2 + 8 or abs(y - py) > bh / 2 + 8

    for i, (x, y) in enumerate(pts):
        out.append(box(x - bw / 2, y - bh / 2, bw, bh, "sv-accent" if i == 0 else "sv-box"))
        out.append(tlines(x, y, wrap(f"{i + 1}. {steps[i]}", bw - 14, 13, 2), "sv-text", size=13))
    for i in range(n):  # 화살표(호): 상자 가장자리 밖에서 시작하고 끝난다
        j = (i + 1) % n
        a1, a2 = ang(i), ang(i) + 2 * math.pi / n
        while a1 < a2 and not outside(a1, i):
            a1 += 0.01
        while a2 > a1 and not outside(a2, j):
            a2 -= 0.01
        if a2 - a1 < 0.05:
            continue
        x1, y1 = pos(a1)
        x2, y2 = pos(a2)
        out.append(f'<path class="sv-line" marker-end="url(#ar-{uid})" d="M{x1:.0f} {y1:.0f} A {R * 1.25:.0f} {R:.0f} 0 0 1 {x2:.0f} {y2:.0f}"/>')
    if spec.get("center"):
        out.append(tlines(cx, cy, wrap(spec["center"], 150, 15, 2), "sv-head", size=15))
    return wrap_svg(spec, cy + R + bh / 2 + 16, "".join(out), uid)


def timeline(spec, uid):
    ev = spec["events"][:7]
    n = len(ev)
    y = 70
    x0, x1 = 50, W - 50
    out = [f'<line class="sv-acc-line" x1="{x0 - 20}" y1="{y}" x2="{x1 + 20}" y2="{y}" marker-end="url(#ar-{uid})"/>']
    step = (x1 - x0) / max(1, n - 1)
    cw = min(150, step - 8) if n > 1 else 200
    max_y = y
    for i, e in enumerate(ev):
        x = x0 + i * step if n > 1 else W / 2
        out.append(f'<circle class="sv-accent" cx="{x:.0f}" cy="{y}" r="7"/>')
        out.append(tlines(x, y - 26, wrap(e.get("time", ""), cw, 12, 1), "sv-muted", size=12))
        lab = wrap(e.get("label", ""), cw, 13, 3)
        out.append(tlines(x, y + 22 + (len(lab) - 1) * 8, lab, "sv-head" if len(lab) == 1 else "sv-text", size=13))
        yy = y + 30 + len(lab) * 17
        if e.get("note"):
            nl = wrap(e["note"], cw, 12, 3)
            out.append(tlines(x, yy + (len(nl) - 1) * 8, nl, "sv-muted", size=12))
            yy += len(nl) * 16
        max_y = max(max_y, yy)
    return wrap_svg(spec, max_y + 14, "".join(out), uid)


def bars(spec, uid):
    items = spec["items"][:8]
    unit = spec.get("unit", "")
    hi = spec.get("highlight")
    vmax = max(abs(float(i["value"])) for i in items) or 1
    lw = 150
    bw_max = W - 40 - lw - 70
    out, y = [], 18
    for k, it in enumerate(items):
        lab = wrap(it["label"], lw - 12, 13, 2)
        w = bw_max * abs(float(it["value"])) / vmax
        out.append(tlines(20 + lw - 10, y + 13, lab, "sv-text", "end", 13))
        out.append(box(20 + lw, y, max(w, 2), 26, "sv-accent" if k == hi or hi is None and k == 0 else "sv-box", 5))
        v = it["value"]
        vs = f"{v:g}" if isinstance(v, (int, float)) else str(v)
        out.append(f'<text class="sv-text" x="{20 + lw + w + 8:.0f}" y="{y + 18:.0f}">{escape(vs + unit)}</text>')
        y += 40
    if spec.get("source"):
        out.append(f'<text class="sv-muted" x="20" y="{y + 8:.0f}">{escape("출처: " + spec["source"])}</text>')
        y += 18
    return wrap_svg(spec, y + 4, "".join(out), uid)


RENDERERS = {"flow": flow, "compare": compare, "hierarchy": hierarchy,
             "cycle": cycle, "timeline": timeline, "bars": bars}


def render(spec, uid="v"):
    t = spec.get("type")
    if t not in RENDERERS:
        raise ValueError(f"지원하지 않는 SVG 유형: {t} (가능: {', '.join(RENDERERS)})")
    return RENDERERS[t](spec, uid)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        print(render(json.load(f)))
