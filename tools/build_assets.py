#!/usr/bin/env python3
"""Generate the animated SVG assets used by the profile README.

Stdlib only. Run from anywhere:

    python3 tools/build_assets.py

Writes assets/hero.svg, assets/orbit.svg, assets/timeline.svg,
assets/divider.svg and assets/footer.svg.

The 3D effects are real projections: every frame of the rotating
polyhedron, the orbiting badges and the tech carousel is computed here
and baked into SMIL <animate> value lists, so the SVGs animate on GitHub
(which strips JavaScript but keeps SVG/CSS animation inside <img>).
Edit CONFIG and re-run to change any text.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "assets"

CONFIG = {
    "name": "Naman Lashkari",
    "role": "Senior MTS @ Salesforce",
    "org": "Hyperforce Runtime Platform",
    "status": "building multi-cloud + AI agents",
    "phrases": [
        "Taking Salesforce services multi-cloud",
        "Shipping AI agents & dev tooling",
        "Kubernetes · Terraform · Helm · mTLS",
        "Ex-Wayfair · Slice · Cisco",
    ],
    "chips": ["Bengaluru, IN", "Multi-cloud", "AI Agents", "Distributed Systems"],
    "satellites": [("AWS", "#FF9900"), ("GCP", "#4F9DFF"), ("K8s", "#7AA2FF"), ("AI", "#F472B6")],
    "carousel": [
        "Hyperforce", "AWS", "Google Cloud", "Kubernetes", "Terraform", "Helm",
        "Spinnaker", "OpenTelemetry", "AI Agents", "gVisor", "LLM Gateway", "Claude Code",
    ],
    "timeline": [
        ("2019", "Cisco", "API gateways · Kong · K8s", "#049FD9"),
        ("2022", "Slice", "Fintech · KYC · Kafka", "#A78BFA"),
        ("2023", "Wayfair", "Checkout · Fintech · Data", "#C084FC"),
        ("NOW", "Salesforce", "Hyperforce · Multi-cloud · AI", "#00A1E0"),
    ],
}

SANS = "'Segoe UI', Ubuntu, 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

C = {
    "bg0": "#05081A",
    "bg1": "#0B1236",
    "bg2": "#1A0B33",
    "cyan": "#22D3EE",
    "sky": "#38BDF8",
    "sf": "#00A1E0",
    "violet": "#8B5CF6",
    "pink": "#F472B6",
    "green": "#34D399",
    "white": "#F8FAFC",
    "text": "#CBD5E1",
    "muted": "#94A3B8",
}

REDUCED_MOTION = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"


# ---------------------------------------------------------------- helpers
def f1(v: float) -> str:
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def f2(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".") or "0"


def vlist(xs, fmt=f1) -> str:
    return ";".join(fmt(x) for x in xs)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rot_x(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x, y * c - z * s, y * s + z * c)


def rot_y(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x * c + z * s, y, -x * s + z * c)


def rot_z(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x * c - y * s, x * s + y * c, z)


def project(p, cx, cy, r, dist=5.0):
    """Perspective projection; +z points at the viewer. Returns (sx, sy, z, k)."""
    x, y, z = p
    k = dist / (dist - z)
    return cx + x * r * k, cy - y * r * k, z, k


def anim(attr, values, dur, extra=""):
    return (f'<animate attributeName="{attr}" values="{values}" dur="{dur}s" '
            f'repeatCount="indefinite"{extra}/>')


def save(name: str, parts: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    data = "\n".join(parts) + "\n"
    (OUT / name).write_text(data, encoding="utf-8")
    print(f"wrote assets/{name}  ({len(data) / 1024:.1f} KB)")


# ------------------------------------------------------------- geometry
def icosahedron():
    phi = (1 + 5 ** 0.5) / 2
    raw = []
    for a in (-1, 1):
        for b in (-phi, phi):
            raw += [(0, a, b), (a, b, 0), (b, 0, a)]
    n = math.sqrt(1 + phi * phi)
    verts = [(x / n, y / n, z / n) for x, y, z in raw]
    edges = []
    for i in range(len(verts)):
        for j in range(i + 1, len(verts)):
            if abs(math.dist(raw[i], raw[j]) - 2.0) < 1e-6:
                edges.append((i, j))
    assert len(verts) == 12 and len(edges) == 30
    return verts, edges


def octahedron():
    verts = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    edges = [(i, j) for i in range(6) for j in range(i + 1, 6) if i // 2 != j // 2]
    assert len(edges) == 12
    return verts, edges


def wireframe(verts, edges, tf, frames, dur, cx, cy, r, color, width, scale=1.0,
              min_op=0.12, dot=3.0):
    """Bake a rotating wireframe: one <path> per edge, one <circle> per vertex."""
    proj = []
    for f in range(frames + 1):  # last frame == first frame -> seamless loop
        t = (f % frames) / frames
        pts = []
        for v in verts:
            p = tf((v[0] * scale, v[1] * scale, v[2] * scale), t)
            pts.append(project(p, cx, cy, r))
        proj.append(pts)

    def depth(z):  # z in [-scale, scale] -> 0..1
        return clamp((z / scale + 1) / 2)

    out = []
    for i, j in edges:
        ds, ops = [], []
        for pts in proj:
            (x1, y1, z1, _), (x2, y2, z2, _) = pts[i], pts[j]
            ds.append(f"M{f1(x1)} {f1(y1)}L{f1(x2)} {f1(y2)}")
            ops.append(min_op + (1 - min_op) * depth((z1 + z2) / 2) ** 1.4)
        out.append(
            f'<path d="{ds[0]}" stroke="{color}" stroke-width="{width}" '
            f'stroke-linecap="round" fill="none">'
            + anim("d", ";".join(ds), dur)
            + anim("stroke-opacity", vlist(ops, f2), dur)
            + "</path>"
        )
    for i in range(len(verts)):
        xs = [pts[i][0] for pts in proj]
        ys = [pts[i][1] for pts in proj]
        rs = [dot * (0.55 + 0.65 * depth(pts[i][2])) for pts in proj]
        os_ = [0.25 + 0.75 * depth(pts[i][2]) for pts in proj]
        out.append(
            f'<circle cx="{f1(xs[0])}" cy="{f1(ys[0])}" r="{f1(rs[0])}" fill="{C["white"]}">'
            + anim("cx", vlist(xs), dur) + anim("cy", vlist(ys), dur)
            + anim("r", vlist(rs, f2), dur) + anim("opacity", vlist(os_, f2), dur)
            + "</circle>"
        )
    return out


# ------------------------------------------------------------------ hero
def hero():
    W, H = 1200, 440
    rnd = random.Random(42)
    cx, cy, R = 938, 196, 108
    horizon = 330
    a = []
    a.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">')
    a.append(f'<title id="t">{esc(CONFIG["name"])}: {esc(CONFIG["role"])}</title>')
    a.append('<desc id="d">Animated banner: a rotating 3D wireframe orbited by AWS, GCP, '
             'Kubernetes and AI badges over a perspective grid.</desc>')

    a.append(f"""<style>
.tw{{animation:tw 4s ease-in-out infinite}}
@keyframes tw{{0%,100%{{opacity:.12}}50%{{opacity:.95}}}}
.b1{{animation:d1 16s ease-in-out infinite alternate}}
.b2{{animation:d2 21s ease-in-out infinite alternate}}
.b3{{animation:d3 18s ease-in-out infinite alternate}}
@keyframes d1{{to{{transform:translate(90px,40px)}}}}
@keyframes d2{{to{{transform:translate(-120px,-30px)}}}}
@keyframes d3{{to{{transform:translate(-60px,60px)}}}}
.core{{animation:core 3.2s ease-in-out infinite}}
@keyframes core{{0%,100%{{opacity:.55}}50%{{opacity:1}}}}
.cur{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.live{{animation:live 1.6s ease-out infinite}}
@keyframes live{{0%{{opacity:.9;r:4px}}100%{{opacity:0;r:11px}}}}
{REDUCED_MOTION}
</style>""")

    a.append(f"""<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{C['bg0']}"/><stop offset=".55" stop-color="{C['bg1']}"/>
  <stop offset="1" stop-color="{C['bg2']}"/>
</linearGradient>
<linearGradient id="border" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="{C['cyan']}"/><stop offset=".5" stop-color="{C['violet']}"/>
  <stop offset="1" stop-color="{C['pink']}"/>
</linearGradient>
<linearGradient id="ng" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="640" y2="0" spreadMethod="reflect">
  <stop offset="0" stop-color="#E0F2FE"/><stop offset=".3" stop-color="#FFFFFF"/>
  <stop offset=".55" stop-color="{C['sky']}"/><stop offset=".8" stop-color="{C['violet']}"/>
  <stop offset="1" stop-color="{C['pink']}"/>
  <animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="1280 0" dur="9s" repeatCount="indefinite"/>
</linearGradient>
<radialGradient id="core"><stop offset="0" stop-color="{C['cyan']}" stop-opacity=".55"/>
  <stop offset=".45" stop-color="{C['violet']}" stop-opacity=".22"/><stop offset="1" stop-color="{C['violet']}" stop-opacity="0"/>
</radialGradient>
<linearGradient id="gm" gradientUnits="userSpaceOnUse" x1="0" y1="{horizon}" x2="0" y2="{H}">
  <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".3" stop-color="#fff" stop-opacity=".55"/>
  <stop offset="1" stop-color="#fff"/>
</linearGradient>
<mask id="gridMask" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">
  <rect x="0" y="{horizon}" width="{W}" height="{H - horizon}" fill="url(#gm)"/>
</mask>
<clipPath id="card"><rect width="{W}" height="{H}" rx="28"/></clipPath>
<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="55"/></filter>
<filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
  <feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="soft" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="9"/></filter>
</defs>""")

    a.append('<g clip-path="url(#card)">')
    a.append(f'<rect width="{W}" height="{H}" fill="url(#bg)"/>')
    # aurora blobs
    a.append(f'<circle class="b1" cx="170" cy="70" r="210" fill="{C["violet"]}" opacity=".32" filter="url(#blur)"/>')
    a.append(f'<circle class="b2" cx="700" cy="430" r="230" fill="{C["sf"]}" opacity=".28" filter="url(#blur)"/>')
    a.append(f'<circle class="b3" cx="1080" cy="40" r="190" fill="{C["pink"]}" opacity=".22" filter="url(#blur)"/>')

    # stars
    stars = ['<g fill="#fff">']
    for _ in range(80):
        x, y = rnd.uniform(0, W), rnd.uniform(0, horizon - 10)
        r = rnd.uniform(0.5, 1.5)
        stars.append(f'<circle class="tw" cx="{f1(x)}" cy="{f1(y)}" r="{f2(r)}" '
                     f'style="animation-delay:-{f2(rnd.uniform(0, 4))}s;'
                     f'animation-duration:{f2(rnd.uniform(2.5, 5.5))}s"/>')
    stars.append("</g>")
    a += stars

    # synthwave perspective grid
    a.append(f'<g mask="url(#gridMask)" stroke="{C["pink"]}" stroke-width="1.1">')
    vx = 600
    for i in range(-18, 19):
        a.append(f'<line x1="{vx + i * 15}" y1="{horizon}" x2="{vx + i * 118}" y2="{H}" stroke-opacity=".5"/>')
    n_lines, period, fr = 10, 4.2, 30
    ys = [horizon + (H - horizon) * (k / fr) ** 2.2 for k in range(fr + 1)]
    ops = [0.2 + 0.75 * (k / fr) for k in range(fr + 1)]
    for n in range(n_lines):
        begin = f' begin="-{f2(period * n / n_lines)}s"'
        a.append(f'<line x1="0" x2="{W}" y1="{horizon}" y2="{horizon}">'
                 + anim("y1", vlist(ys), period, begin) + anim("y2", vlist(ys), period, begin)
                 + anim("stroke-opacity", vlist(ops, f2), period, begin) + "</line>")
    a.append("</g>")
    a.append(f'<rect x="0" y="{horizon - 14}" width="{W}" height="28" fill="{C["cyan"]}" opacity=".18" filter="url(#soft)"/>')
    a.append(f'<line x1="0" x2="{W}" y1="{horizon}" y2="{horizon}" stroke="{C["cyan"]}" stroke-opacity=".7" stroke-width="1.4"/>')

    # --- 3D orbit (back half drawn before the polyhedron, front half after)
    orbit_r = 1.62
    tilt_x, tilt_z = math.radians(17), math.radians(-13)

    def orbit_pt(phi):
        p = (orbit_r * math.cos(phi), 0.0, orbit_r * math.sin(phi))
        return rot_z(rot_x(p, tilt_x), tilt_z)

    def arc(lo, hi, steps=90):
        pts = [project(orbit_pt(lo + (hi - lo) * s / steps), cx, cy, R) for s in range(steps + 1)]
        return "M" + "L".join(f"{f1(x)} {f1(y)}" for x, y, _, _ in pts)

    back_arc = (f'<path d="{arc(math.pi, 2 * math.pi)}" fill="none" stroke="{C["sky"]}" '
                f'stroke-opacity=".28" stroke-width="1.2" stroke-dasharray="3 6"/>')
    front_arc = (f'<path d="{arc(0, math.pi)}" fill="none" stroke="{C["sky"]}" '
                 f'stroke-opacity=".7" stroke-width="1.6"/>')

    sat_frames, sat_dur = 72, 18
    back_sats, front_sats = [], []
    sats = CONFIG["satellites"]
    for k, (label, col) in enumerate(sats):
        xs, ys_, ss, ofs, obs = [], [], [], [], []
        for f in range(sat_frames + 1):
            phi = 2 * math.pi * (k / len(sats) + (f % sat_frames) / sat_frames)
            x, y, z, kk = project(orbit_pt(phi), cx, cy, R)
            zn = z / orbit_r
            xs.append(f"{f1(x)},{f1(y)}")
            ss.append(f2(0.72 + 0.45 * (zn + 1) / 2))
            dz = (zn + 1) / 2
            ofs.append(clamp((zn + 0.12) / 0.24) * (0.55 + 0.45 * dz))
            obs.append(clamp((0.12 - zn) / 0.24) * 0.6)
        badge = (f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(ss)}" '
                 f'dur="{sat_dur}s" repeatCount="indefinite"/>'
                 f'<circle r="12" fill="none" stroke="{col}" stroke-opacity=".45"/>'
                 f'<circle r="5.5" fill="{col}" filter="url(#glow)"/>'
                 f'<text x="17" y="5" font-family="{MONO}" font-size="14" font-weight="700" '
                 f'fill="{C["white"]}">{esc(label)}</text></g>')
        move = (f'<animateTransform attributeName="transform" type="translate" values="{";".join(xs)}" '
                f'dur="{sat_dur}s" repeatCount="indefinite"/>')
        back_sats.append(f'<g opacity="0">{move}{anim("opacity", vlist(obs, f2), sat_dur)}{badge}</g>')
        front_sats.append(f'<g opacity="0">{move}{anim("opacity", vlist(ofs, f2), sat_dur)}{badge}</g>')

    a.append(back_arc)
    a += back_sats
    a.append(f'<circle class="core" cx="{cx}" cy="{cy}" r="96" fill="url(#core)"/>')

    iv, ie = icosahedron()
    ov, oe = octahedron()

    def outer_tf(p, t):
        return rot_z(rot_x(rot_y(p, 2 * math.pi * t), math.radians(-20)), math.radians(9))

    def inner_tf(p, t):
        return rot_y(rot_x(p, -4 * math.pi * t), 2 * math.pi * t)

    a.append('<g filter="url(#glow)">')
    a += wireframe(ov, oe, inner_tf, 48, 24, cx, cy, R, C["pink"], 1.6, scale=0.5, min_op=0.2, dot=2.4)
    a += wireframe(iv, ie, outer_tf, 48, 24, cx, cy, R, C["cyan"], 1.8, min_op=0.1, dot=3.2)
    a.append("</g>")
    a.append(front_arc)
    a += front_sats

    # --- text block
    x0 = 64
    a.append(f'<text x="{x0}" y="86" font-family="{MONO}" font-size="18" fill="{C["muted"]}">'
             f'<tspan fill="{C["cyan"]}">~/naman</tspan> <tspan fill="{C["pink"]}">$</tspan> '
             f'<tspan fill="{C["white"]}">whoami</tspan></text>')
    a.append(f'<text x="{x0 - 2}" y="160" font-family="{SANS}" font-size="66" font-weight="800" '
             f'letter-spacing="-1.5" fill="{C["violet"]}" opacity=".45" filter="url(#soft)">{esc(CONFIG["name"])}</text>')
    a.append(f'<text x="{x0 - 2}" y="160" font-family="{SANS}" font-size="66" font-weight="800" '
             f'letter-spacing="-1.5" fill="url(#ng)">{esc(CONFIG["name"])}</text>')
    a.append(f'<text x="{x0}" y="202" font-family="{SANS}" font-size="22" font-weight="600" fill="{C["text"]}">'
             f'{esc(CONFIG["role"])} <tspan fill="{C["muted"]}">·</tspan> '
             f'<tspan fill="{C["sky"]}">{esc(CONFIG["org"])}</tspan></text>')

    # typing line: per-phrase clip rects + one moving cursor, baked at 50 ms ticks
    ty, fs = 250, 20
    cw = fs * 0.6
    prompt_w = 2 * cw
    tx = x0 + prompt_w
    a.append(f'<text x="{x0}" y="{ty}" font-family="{MONO}" font-size="{fs}" font-weight="700" fill="{C["pink"]}">&gt;</text>')
    dt, t_type, t_hold, t_erase, t_gap = 0.05, 0.06, 1.9, 0.022, 0.4
    sched, t = [], 0.0
    for p in CONFIG["phrases"]:
        n = len(p)
        sched.append((t, n))
        t += n * t_type + t_hold + n * t_erase + t_gap
    total = t
    ticks = int(round(total / dt))

    def chars_at(i, tt):
        start, n = sched[i]
        u = tt - start
        if u < 0:
            return 0
        if u < n * t_type:
            return int(u / t_type) + 1
        u -= n * t_type
        if u < t_hold:
            return n
        u -= t_hold
        if u < n * t_erase:
            return max(0, n - int(u / t_erase) - 1)
        return 0

    cursor = []
    for i, phrase in enumerate(CONFIG["phrases"]):
        widths = []
        for k in range(ticks):
            widths.append(chars_at(i, k * dt) * cw)
        a.append(f'<clipPath id="tc{i}"><rect x="{f1(tx)}" y="{ty - fs - 4}" height="{fs + 12}" width="0">'
                 + anim("width", vlist(widths), f2(total), ' calcMode="discrete"') + "</rect></clipPath>")
        a.append(f'<text x="{f1(tx)}" y="{ty}" font-family="{MONO}" font-size="{fs}" fill="{C["white"]}" '
                 f'textLength="{f1(len(phrase) * cw)}" lengthAdjust="spacing" clip-path="url(#tc{i})">{esc(phrase)}</text>')
    for k in range(ticks):
        tt = k * dt
        active = 0
        for i, (start, _) in enumerate(sched):
            if tt >= start:
                active = i
        cursor.append(tx + chars_at(active, tt) * cw + 2)
    a.append(f'<rect class="cur" x="{f1(tx)}" y="{ty - fs + 2}" width="{f1(cw * 0.85)}" height="{fs + 2}" '
             f'fill="{C["cyan"]}" opacity=".9">' + anim("x", vlist(cursor), f2(total), ' calcMode="discrete"') + "</rect>")

    # chips
    cx0, chip_y = x0, 282
    for label in CONFIG["chips"]:
        w = len(label) * 8.2 + 38
        a.append(f'<g transform="translate({f1(cx0)},{chip_y})">'
                 f'<rect width="{f1(w)}" height="32" rx="16" fill="#0F172A" fill-opacity=".72" '
                 f'stroke="{C["sky"]}" stroke-opacity=".45"/>'
                 f'<circle cx="16" cy="16" r="4" fill="{C["cyan"]}"/>'
                 f'<text x="28" y="21" font-family="{SANS}" font-size="14.5" font-weight="600" '
                 f'fill="{C["text"]}">{esc(label)}</text></g>')
        cx0 += w + 10

    # live status pill (top right)
    status = CONFIG["status"]
    sw = len(status) * 7.6 + 40
    sx = W - 36 - sw
    a.append(f'<g transform="translate({f1(sx)},24)">'
             f'<rect width="{f1(sw)}" height="28" rx="14" fill="#0F172A" fill-opacity=".7" stroke="{C["green"]}" stroke-opacity=".4"/>'
             f'<circle class="live" cx="16" cy="14" r="4" fill="none" stroke="{C["green"]}" stroke-width="2"/>'
             f'<circle cx="16" cy="14" r="4" fill="{C["green"]}"/>'
             f'<text x="28" y="18.5" font-family="{MONO}" font-size="12.5" fill="{C["text"]}">{esc(status)}</text></g>')

    a.append("</g>")  # card clip
    a.append(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="27.5" fill="none" '
             f'stroke="url(#border)" stroke-opacity=".55" stroke-width="1.5"/>')
    a.append("</svg>")
    save("hero.svg", a)


# -------------------------------------------------------------- carousel
def carousel():
    W, H = 1000, 270
    cx, cy, R, tilt = 500, 138, 392, 94
    items = CONFIG["carousel"]
    palette = [C["sf"], C["cyan"], C["violet"], C["pink"], "#FBBF24", C["green"]]
    frames, dur = 72, 40
    a = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-labelledby="t">',
         '<title id="t">Now at Salesforce: a 3D carousel of the platform tech I work with</title>',
         f"""<style>
.ring{{animation:dash 14s linear infinite}}
@keyframes dash{{to{{stroke-dashoffset:-400}}}}
.pulse{{animation:pl 3.6s ease-in-out infinite}}
@keyframes pl{{0%,100%{{opacity:.55}}50%{{opacity:1}}}}
{REDUCED_MOTION}
</style>""",
         f"""<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{C['bg0']}"/><stop offset="1" stop-color="{C['bg1']}"/>
</linearGradient>
<linearGradient id="border" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="{C['sf']}"/><stop offset="1" stop-color="{C['violet']}"/>
</linearGradient>
<linearGradient id="tg" gradientUnits="userSpaceOnUse" x1="300" y1="0" x2="700" y2="0" spreadMethod="reflect">
  <stop offset="0" stop-color="#FFFFFF"/><stop offset=".5" stop-color="{C['sky']}"/><stop offset="1" stop-color="{C['violet']}"/>
  <animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="800 0" dur="8s" repeatCount="indefinite"/>
</linearGradient>
<radialGradient id="halo"><stop offset="0" stop-color="{C['sf']}" stop-opacity=".45"/><stop offset="1" stop-color="{C['sf']}" stop-opacity="0"/></radialGradient>
<linearGradient id="pill" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#1E293B" stop-opacity=".95"/><stop offset="1" stop-color="#0F172A" stop-opacity=".95"/>
</linearGradient>
<clipPath id="card"><rect width="{W}" height="{H}" rx="24"/></clipPath>
<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="40"/></filter>
</defs>""",
         '<g clip-path="url(#card)">',
         f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
         f'<circle class="pulse" cx="{cx}" cy="{cy + 6}" r="210" fill="url(#halo)"/>',
         f'<circle cx="90" cy="250" r="130" fill="{C["violet"]}" opacity=".22" filter="url(#blur)"/>',
         f'<circle cx="930" cy="30" r="130" fill="{C["pink"]}" opacity=".16" filter="url(#blur)"/>',
         f'<ellipse class="ring" cx="{cx}" cy="{cy}" rx="{R}" ry="{tilt}" fill="none" stroke="{C["sky"]}" '
         f'stroke-opacity=".35" stroke-width="1.3" stroke-dasharray="2 8"/>']

    back, front = [], []
    n = len(items)
    for k, label in enumerate(items):
        col = palette[k % len(palette)]
        pos, sc, ofr, obk = [], [], [], []
        for f in range(frames + 1):
            ang = 2 * math.pi * (k / n + (f % frames) / frames)
            c = math.cos(ang)
            depth = (1 + c) / 2
            pos.append(f"{f1(cx + R * math.sin(ang))},{f1(cy + tilt * c)}")
            sc.append(f2(0.6 + 0.48 * depth))
            ofr.append(clamp((c + 0.1) / 0.2) * (0.4 + 0.6 * depth))
            obk.append(clamp((0.1 - c) / 0.2) * (0.16 + 0.5 * depth))
        w = len(label) * 8.6 + 44
        pill = (f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(sc)}" '
                f'dur="{dur}s" repeatCount="indefinite"/>'
                f'<rect x="{f1(-w / 2)}" y="-17" width="{f1(w)}" height="34" rx="17" fill="url(#pill)" '
                f'stroke="{col}" stroke-opacity=".85" stroke-width="1.4"/>'
                f'<circle cx="{f1(-w / 2 + 17)}" cy="0" r="4.5" fill="{col}"/>'
                f'<text x="9" y="5.5" text-anchor="middle" font-family="{SANS}" font-size="15.5" '
                f'font-weight="600" fill="{C["white"]}">{esc(label)}</text></g>')
        move = (f'<animateTransform attributeName="transform" type="translate" values="{";".join(pos)}" '
                f'dur="{dur}s" repeatCount="indefinite"/>')
        back.append(f'<g opacity="0">{move}{anim("opacity", vlist(obk, f2), dur)}{pill}</g>')
        front.append(f'<g opacity="0">{move}{anim("opacity", vlist(ofr, f2), dur)}{pill}</g>')

    a += back
    a.append(f'<text x="{cx}" y="{cy - 30}" text-anchor="middle" font-family="{MONO}" font-size="13" '
             f'letter-spacing="5" fill="{C["cyan"]}">HYPERFORCE RUNTIME PLATFORM</text>')
    a.append(f'<text x="{cx}" y="{cy + 14}" text-anchor="middle" font-family="{SANS}" font-size="44" '
             f'font-weight="800" letter-spacing="-1" fill="url(#tg)">Now @ Salesforce</text>')
    a.append(f'<text x="{cx}" y="{cy + 40}" text-anchor="middle" font-family="{SANS}" font-size="15" '
             f'fill="{C["muted"]}">multi-cloud runtime · platform automation · AI agents</text>')
    a += front
    a.append("</g>")
    a.append(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="23.5" fill="none" '
             f'stroke="url(#border)" stroke-opacity=".5" stroke-width="1.5"/>')
    a.append("</svg>")
    save("orbit.svg", a)


# -------------------------------------------------------------- timeline
def timeline():
    W, H = 1000, 230
    y = 112
    x_l, x_r = 70, 930
    nodes = CONFIG["timeline"]
    xs = [130 + i * (740 / (len(nodes) - 1)) for i in range(len(nodes))]
    length = x_r - x_l
    a = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-labelledby="t">',
         '<title id="t">Career timeline: Cisco 2019, Slice 2022, Wayfair 2023, Salesforce now</title>',
         f"""<style>
.draw{{stroke-dasharray:{length};stroke-dashoffset:{length};animation:draw 1.8s ease-out .2s forwards}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}
.zip{{stroke-dasharray:70 {length + 140};animation:zip 3.2s cubic-bezier(.6,0,.4,1) 2s infinite}}
@keyframes zip{{from{{stroke-dashoffset:70}}to{{stroke-dashoffset:-{length + 70}}}}}
.in{{opacity:0;animation:in .7s cubic-bezier(.2,.9,.3,1.3) forwards}}
@keyframes in{{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:none}}}}
.ring{{transform-box:fill-box;transform-origin:center;animation:ring 2.4s ease-out infinite}}
@keyframes ring{{from{{transform:scale(1);opacity:.8}}to{{transform:scale(2.6);opacity:0}}}}
@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}.draw{{stroke-dashoffset:0}}.in{{opacity:1}}}}
</style>""",
         f"""<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{C['bg0']}"/><stop offset="1" stop-color="{C['bg2']}"/>
</linearGradient>
<linearGradient id="track" x1="{x_l}" y1="0" x2="{x_r}" y2="0" gradientUnits="userSpaceOnUse">
  <stop offset="0" stop-color="#049FD9"/><stop offset=".4" stop-color="{C['violet']}"/>
  <stop offset=".7" stop-color="#C084FC"/><stop offset="1" stop-color="{C['sf']}"/>
</linearGradient>
<linearGradient id="border" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="{C['cyan']}"/><stop offset="1" stop-color="{C['violet']}"/>
</linearGradient>
<filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
  <feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<clipPath id="card"><rect width="{W}" height="{H}" rx="24"/></clipPath>
</defs>""",
         '<g clip-path="url(#card)">',
         f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
         f'<line x1="{x_l}" y1="{y}" x2="{x_r}" y2="{y}" stroke="#1E293B" stroke-width="6" stroke-linecap="round"/>',
         f'<line class="draw" x1="{x_l}" y1="{y}" x2="{x_r}" y2="{y}" stroke="url(#track)" stroke-width="4" stroke-linecap="round"/>',
         f'<line class="zip" x1="{x_l}" y1="{y}" x2="{x_r}" y2="{y}" stroke="#fff" stroke-width="4" '
         f'stroke-linecap="round" filter="url(#glow)"/>']

    for i, (year, name, tag, col) in enumerate(nodes):
        x = xs[i]
        last = i == len(nodes) - 1
        delay = 0.35 + i * 0.32
        g = [f'<g class="in" style="animation-delay:{f2(delay)}s">']
        yw = len(year) * 9.5 + 26
        g.append(f'<rect x="{f1(x - yw / 2)}" y="{y - 62}" width="{f1(yw)}" height="26" rx="13" '
                 f'fill="{col}" fill-opacity=".16" stroke="{col}" stroke-opacity=".7"/>')
        g.append(f'<text x="{f1(x)}" y="{y - 44}" text-anchor="middle" font-family="{MONO}" font-size="14" '
                 f'font-weight="700" fill="{C["white"]}">{year}</text>')
        if last:
            g.append(f'<circle class="ring" cx="{f1(x)}" cy="{y}" r="11" fill="none" stroke="{col}" stroke-width="2"/>')
            g.append(f'<circle class="ring" cx="{f1(x)}" cy="{y}" r="11" fill="none" stroke="{col}" '
                     f'stroke-width="2" style="animation-delay:1.2s"/>')
        g.append(f'<circle cx="{f1(x)}" cy="{y}" r="{13 if last else 10}" fill="{C["bg0"]}" stroke="{col}" '
                 f'stroke-width="3.5" filter="url(#glow)"/>')
        g.append(f'<circle cx="{f1(x)}" cy="{y}" r="{5 if last else 4}" fill="{col}"/>')
        g.append(f'<text x="{f1(x)}" y="{y + 50}" text-anchor="middle" font-family="{SANS}" font-size="22" '
                 f'font-weight="800" fill="{C["white"]}">{esc(name)}</text>')
        g.append(f'<text x="{f1(x)}" y="{y + 74}" text-anchor="middle" font-family="{SANS}" font-size="13.5" '
                 f'fill="{C["muted"]}">{esc(tag)}</text>')
        g.append("</g>")
        a += g

    a.append("</g>")
    a.append(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{H - 1.5}" rx="23.5" fill="none" '
             f'stroke="url(#border)" stroke-opacity=".45" stroke-width="1.5"/>')
    a.append("</svg>")
    save("timeline.svg", a)


# --------------------------------------------------------------- divider
def divider():
    W, H = 1000, 6
    save("divider.svg", [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="presentation">',
        f"""<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="500" y2="0" spreadMethod="reflect">
<stop offset="0" stop-color="{C['cyan']}" stop-opacity="0"/><stop offset=".35" stop-color="{C['cyan']}"/>
<stop offset=".65" stop-color="{C['violet']}"/><stop offset="1" stop-color="{C['pink']}" stop-opacity="0"/>
<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="1000 0" dur="6s" repeatCount="indefinite"/>
</linearGradient></defs>""",
        f'<rect y="1.5" width="{W}" height="3" rx="1.5" fill="url(#g)"/>',
        "</svg>",
    ])


# ---------------------------------------------------------------- footer
def footer():
    W, H = 1200, 190

    def wave(base, amp, lam, width=W * 2 + 400):
        pts = []
        x = -200
        while x <= width:
            pts.append(f"{f1(x)} {f1(base + amp * math.sin(2 * math.pi * x / lam))}")
            x += 10
        return f'M{pts[0]}L' + "L".join(pts[1:]) + f"L{width} {H}L-200 {H}Z"

    layers = [
        (128, 12, 600, C["violet"], 0.35, 14),
        (140, 10, 400, C["sf"], 0.45, 9),
        (152, 8, 300, C["cyan"], 0.55, 6),
    ]
    a = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-labelledby="t">',
         '<title id="t">Thanks for stopping by</title>',
         "<style>"
         + "".join(f".w{i}{{animation:w{i} {d}s linear infinite}}"
                   f"@keyframes w{i}{{to{{transform:translateX(-{lam}px)}}}}"
                   for i, (_, _, lam, _, _, d) in enumerate(layers))
         + ".tw{animation:tw 3s ease-in-out infinite}@keyframes tw{0%,100%{opacity:.2}50%{opacity:1}}"
         + REDUCED_MOTION + "</style>",
         f"""<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{C['bg1']}"/><stop offset="1" stop-color="{C['bg2']}"/>
</linearGradient>
<linearGradient id="tg" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="{C['cyan']}"/><stop offset=".5" stop-color="#FFFFFF"/><stop offset="1" stop-color="{C['pink']}"/>
</linearGradient>
<clipPath id="card"><rect width="{W}" height="{H}" rx="24"/></clipPath>
</defs>""",
         '<g clip-path="url(#card)">',
         f'<rect width="{W}" height="{H}" fill="url(#bg)"/>']
    rnd = random.Random(3)
    for _ in range(40):
        a.append(f'<circle class="tw" cx="{f1(rnd.uniform(0, W))}" cy="{f1(rnd.uniform(6, 110))}" '
                 f'r="{f2(rnd.uniform(.5, 1.4))}" fill="#fff" style="animation-delay:-{f2(rnd.uniform(0, 3))}s"/>')
    a.append(f'<text x="{W / 2}" y="62" text-anchor="middle" font-family="{SANS}" font-size="30" '
             f'font-weight="800" fill="url(#tg)">Thanks for stopping by</text>')
    a.append(f'<text x="{W / 2}" y="92" text-anchor="middle" font-family="{MONO}" font-size="15" '
             f'fill="{C["muted"]}">let\'s build something that scales  ⟶  naman.lashkari@gmail.com</text>')
    for i, (base, amp, lam, col, op, _) in enumerate(layers):
        a.append(f'<path class="w{i}" d="{wave(base, amp, lam)}" fill="{col}" fill-opacity="{op}"/>')
    a.append("</g></svg>")
    save("footer.svg", a)


if __name__ == "__main__":
    hero()
    carousel()
    timeline()
    divider()
    footer()
