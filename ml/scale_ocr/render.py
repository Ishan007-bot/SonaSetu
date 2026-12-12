"""Synthetic seven-segment scale displays (build.md section 6.1: "synthetic seven-segment
renders in many fonts, blur levels and glare").

render_photo(rng) -> (bgr_image, box_xywh, text)
    A phone-style photo of a scale display: LCD (dark digits, faint ghost segments) or
    LED (bright digits with glow), italic slant, font variants, decimal point, unit label,
    then perspective, rotation, glare, uneven light, blur, noise and JPEG compression.
    `box` imitates the app's guide box: the display panel plus a little slack.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

SEGS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
        "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}
SS = 4  # supersampling for anti-aliased segment edges


@dataclass
class Style:
    kind: str            # "lcd" | "led"
    digit_h: int         # px
    w_ratio: float       # digit width / height
    t_ratio: float       # segment thickness / height
    gap: float           # gap between segments / height
    slant_deg: float
    hexagonal: bool      # pointed segment ends vs. rectangles
    spacing: float       # space between digits / digit width
    positions: int       # digit positions on the display
    decimals: int        # 2 (0.01 g scale) or 3 (0.001 g scale)
    ghost: float         # visibility of unlit segments, 0..1
    seven_with_f: bool   # some fonts draw 7 with a left stroke
    six_top: bool        # 6 with top segment
    nine_bottom: bool    # 9 with bottom segment
    unit_label: bool
    bg: tuple
    fg: tuple


def random_style(rng: np.random.Generator) -> Style:
    kind = "lcd" if rng.random() < 0.65 else "led"
    if kind == "lcd":
        base = rng.uniform(150, 215)
        bg = (base * rng.uniform(0.85, 1.0), base * rng.uniform(0.95, 1.05), base * rng.uniform(0.8, 1.0))
        d = rng.uniform(15, 70)
        fg = (d, d * rng.uniform(0.9, 1.1), d * rng.uniform(0.9, 1.1))
        ghost = rng.choice([0.0, rng.uniform(0.03, 0.15)])
    else:
        bg = tuple(rng.uniform(5, 40, 3))
        fg = [(40, 50, 255), (60, 255, 80), (255, 220, 60), (240, 240, 240), (40, 160, 255)][rng.integers(5)]
        fg = tuple(np.clip(np.array(fg) * rng.uniform(0.8, 1.0), 0, 255))
        ghost = rng.choice([0.0, rng.uniform(0.02, 0.12)])
    return Style(kind=kind, digit_h=int(rng.integers(36, 110)), w_ratio=rng.uniform(0.45, 0.62),
                 t_ratio=rng.uniform(0.09, 0.17), gap=rng.uniform(0.005, 0.025),
                 slant_deg=rng.choice([0.0, rng.uniform(4, 12)]), hexagonal=rng.random() < 0.6,
                 spacing=rng.uniform(0.2, 0.45), positions=int(rng.integers(4, 7)),
                 decimals=int(rng.choice([2, 3], p=[0.4, 0.6])), ghost=float(ghost),
                 seven_with_f=rng.random() < 0.3, six_top=rng.random() < 0.85,
                 nine_bottom=rng.random() < 0.85, unit_label=rng.random() < 0.6,
                 bg=tuple(float(x) for x in bg), fg=tuple(float(x) for x in fg))


def random_reading(rng: np.random.Generator, st: Style) -> str:
    top = 10 ** min(st.positions - st.decimals, 4)      # largest whole part + 1 that fits
    r = rng.random()
    if r < 0.25 or top <= 1:
        whole = 0
    elif r < 0.75 or top <= 100:
        whole = int(rng.integers(1, min(100, top)))
    else:
        whole = int(rng.integers(100, top))
    frac = int(rng.integers(0, 10 ** st.decimals))
    return f"{whole}.{frac:0{st.decimals}d}"


def _segments_for(ch: str, st: Style) -> str:
    s = SEGS[ch]
    if ch == "7" and st.seven_with_f:
        s += "f"
    if ch == "6" and not st.six_top:
        s = s.replace("a", "")
    if ch == "9" and not st.nine_bottom:
        s = s.replace("d", "")
    return s


def _seg_polys(x0: float, H: float, W: float, st: Style) -> dict[str, np.ndarray]:
    t, g = st.t_ratio * H, st.gap * H
    h2 = t / 2

    def horiz(y, xa, xb):
        if st.hexagonal:
            return [(xa, y), (xa + h2, y - h2), (xb - h2, y - h2), (xb, y), (xb - h2, y + h2), (xa + h2, y + h2)]
        return [(xa + h2 * 0.3, y - h2), (xb - h2 * 0.3, y - h2), (xb - h2 * 0.3, y + h2), (xa + h2 * 0.3, y + h2)]

    def vert(x, ya, yb):
        if st.hexagonal:
            return [(x, ya), (x + h2, ya + h2), (x + h2, yb - h2), (x, yb), (x - h2, yb - h2), (x - h2, ya + h2)]
        return [(x - h2, ya + h2 * 0.3), (x + h2, ya + h2 * 0.3), (x + h2, yb - h2 * 0.3), (x - h2, yb - h2 * 0.3)]

    L, R = x0 + h2, x0 + W - h2
    T, M, B = h2, H / 2, H - h2
    polys = {
        "a": horiz(T, L + g, R - g), "g": horiz(M, L + g, R - g), "d": horiz(B, L + g, R - g),
        "f": vert(L, T + g, M - g), "e": vert(L, M + g, B - g),
        "b": vert(R, T + g, M - g), "c": vert(R, M + g, B - g),
    }
    k = math.tan(math.radians(st.slant_deg))
    return {n: np.array([(x + (H - y) * k, y) for x, y in p]) for n, p in polys.items()}


def render_panel(text: str, st: Style, rng: np.random.Generator) -> np.ndarray:
    """Return the display panel as a BGR uint8 image."""
    digits = text.replace(".", "")
    dp_after = text.index(".") - 1 if "." in text else None        # index of digit before the point
    lead = st.positions - len(digits)
    H = st.digit_h
    W = H * st.w_ratio
    step = W * (1 + st.spacing)
    slant_extra = H * math.tan(math.radians(st.slant_deg))
    unit_w = H * 0.55 if st.unit_label else 0
    mx, my = H * rng.uniform(0.25, 0.6), H * rng.uniform(0.2, 0.45)
    pw = int(2 * mx + st.positions * step + slant_extra + unit_w)
    ph = int(2 * my + H)

    lit = np.zeros((ph * SS, pw * SS), np.uint8)
    ghost = np.zeros_like(lit)

    def fill(mask, poly):
        pts = ((poly + [mx, my]) * SS).astype(np.int32)
        cv2.fillPoly(mask, [pts], 255, lineType=cv2.LINE_AA)

    k = math.tan(math.radians(st.slant_deg))
    for pos in range(st.positions):
        ch = digits[pos - lead] if pos >= lead else None
        on = _segments_for(ch, st) if ch else ""
        x0 = pos * step
        for name, poly in _seg_polys(x0, H, W, st).items():
            fill(lit if name in on else ghost, poly)
        # decimal point sits in the gap after this position, on the baseline
        r = st.t_ratio * H * rng.uniform(0.5, 0.65)
        cx = x0 + W + W * st.spacing / 2 + r * 0.2
        cy = H - r
        cx += (H - cy) * k
        is_dp = dp_after is not None and pos - lead == dp_after
        cv2.circle(lit if is_dp else ghost, (int((cx + mx) * SS), int((cy + my) * SS)), int(r * SS), 255, -1,
                   lineType=cv2.LINE_AA)

    if st.unit_label:
        scale = H * rng.uniform(0.009, 0.013) * SS
        org = (int((mx + st.positions * step + slant_extra * 0.6) * SS), int((my + H) * SS))
        cv2.putText(lit, "g", org, cv2.FONT_HERSHEY_SIMPLEX, scale / 2.2, 255,
                    max(1, int(scale * 1.2)), cv2.LINE_AA)

    lit = cv2.resize(lit, (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    ghost = cv2.resize(ghost, (pw, ph), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    alpha = np.clip(lit + ghost * st.ghost, 0, 1)[..., None]
    bg, fg = np.array(st.bg, np.float32), np.array(st.fg, np.float32)
    img = bg * (1 - alpha) + fg * alpha
    if st.kind == "led":  # glow around lit segments
        glow = cv2.GaussianBlur(lit, (0, 0), H * 0.06)[..., None]
        img = img + fg * glow * rng.uniform(0.2, 0.6)
    else:  # LCD: slight shadow of the digits on the back plane
        sh = np.roll(lit, (2, 2), axis=(0, 1))[..., None]
        img = img * (1 - 0.08 * sh)
    return np.clip(img, 0, 255).astype(np.uint8)


def render_photo(rng: np.random.Generator, text: str | None = None, style: Style | None = None,
                 hard: bool = False):
    st = style or random_style(rng)
    text = text or random_reading(rng, st)
    panel = render_panel(text, st, rng)
    ph, pw = panel.shape[:2]

    # scale body around the panel
    bx, by = int(pw * rng.uniform(0.15, 0.6)), int(ph * rng.uniform(0.3, 1.2))
    grey = rng.uniform(15, 55) if rng.random() < 0.6 else rng.uniform(140, 210)   # black or silver
    body_col = np.float32(grey) * rng.uniform(0.94, 1.06, 3).astype(np.float32)
    canvas = np.ones((ph + 2 * by, pw + 2 * bx, 3), np.float32) * body_col
    canvas += rng.normal(0, 4, canvas.shape)
    bez = int(max(2, ph * 0.04))
    cv2.rectangle(canvas, (bx - bez, by - bez), (bx + pw + bez, by + ph + bez),
                  tuple(float(c) for c in body_col * rng.uniform(0.5, 0.8)), -1)
    canvas[by:by + ph, bx:bx + pw] = panel
    h, w = canvas.shape[:2]

    # perspective + rotation
    j = (0.07 if hard else 0.05)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + rng.uniform(-j, j, (4, 2)).astype(np.float32) * [w, h]
    ang = rng.uniform(-6, 6) if hard else rng.uniform(-4, 4)
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    dst = cv2.transform(dst[None], rot)[0].astype(np.float32)
    dst -= dst.min(axis=0)
    out_w, out_h = int(dst[:, 0].max()) + 1, int(dst[:, 1].max()) + 1
    M = cv2.getPerspectiveTransform(src, dst)
    img = cv2.warpPerspective(canvas, M, (out_w, out_h), borderMode=cv2.BORDER_REPLICATE)
    quad = cv2.perspectiveTransform(np.float32([[[bx, by], [bx + pw, by], [bx + pw, by + ph], [bx, by + ph]]]), M)[0]

    # uneven light and glare
    yy, xx = np.mgrid[0:out_h, 0:out_w].astype(np.float32)
    gx, gy = rng.uniform(-1, 1, 2)
    light = 1 + rng.uniform(0, 0.35 if hard else 0.25) * (gx * (xx / out_w - 0.5) + gy * (yy / out_h - 0.5))
    img = img * light[..., None]
    if rng.random() < (0.6 if hard else 0.45):
        cx, cy = rng.uniform(0, out_w), rng.uniform(0, out_h)
        sx, sy = out_w * rng.uniform(0.08, 0.3), out_h * rng.uniform(0.08, 0.3)
        blob = np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))
        img = img + blob[..., None] * rng.uniform(40, 120 if hard else 95)

    # blur, noise, resolution, jpeg
    img = np.clip(img, 0, 255).astype(np.uint8)
    sigma = rng.uniform(0, 1.6 if hard else 1.2)
    if sigma > 0.3:
        img = cv2.GaussianBlur(img, (0, 0), sigma)
    if rng.random() < 0.2:
        k = int(rng.integers(3, 6))
        kern = np.zeros((k, k), np.float32)
        kern[k // 2, :] = 1 / k
        img = cv2.filter2D(img, -1, cv2.warpAffine(kern, cv2.getRotationMatrix2D((k / 2, k / 2), rng.uniform(0, 180), 1), (k, k)))
    img = np.clip(img.astype(np.float32) + rng.normal(0, rng.uniform(1, 9 if hard else 6), img.shape), 0, 255).astype(np.uint8)
    q = int(rng.integers(35 if hard else 45, 95))
    img = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1], cv2.IMREAD_COLOR)

    # the guide box: panel bounds plus slack, like a person framing it by hand
    x1, y1 = quad.min(axis=0)
    x2, y2 = quad.max(axis=0)
    sw, sh = (x2 - x1), (y2 - y1)
    x1 -= sw * rng.uniform(0.0, 0.08); x2 += sw * rng.uniform(0.0, 0.08)
    y1 -= sh * rng.uniform(0.0, 0.15); y2 += sh * rng.uniform(0.0, 0.15)
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(out_w, int(x2)), min(out_h, int(y2))
    return img, (x1, y1, x2 - x1, y2 - y1), text
