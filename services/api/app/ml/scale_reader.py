"""Read a weight from a photo of a scale display (build.md section 6.1).

Reader A: crop -> grayscale -> CLAHE -> deskew by the longest horizontal edge -> local
          background subtraction + threshold (adaptive to glare and uneven light, and drops
          faint "ghost" segments of LCDs) -> italic-slant correction -> connected components
          -> digit cells + decimal point blob -> tiny CNN per cell.
Reader B: PaddleOCR text recognition on the same deskewed crop, digits kept.
Agreement: both normalised; accepted only if equal and shaped like ^\\d{1,4}\\.\\d{2,3}$.
"""
from __future__ import annotations

import logging
import math
import os
import re
import threading
from dataclasses import dataclass, field
from decimal import Decimal

import cv2
import numpy as np

log = logging.getLogger(__name__)

WEIGHT_RE = re.compile(r"^\d{1,4}\.\d{2,3}$")
CROP_H = 200            # crop is resized to this height before processing
CELL = 32               # CNN input is CELL x CELL
MODEL_PATH = os.environ.get("SEVENSEG_MODEL",
                            os.path.join(os.path.dirname(__file__), "models", "sevenseg"))


# ---------------------------------------------------------------- pre-processing

def crop_box(img: np.ndarray, box: tuple[int, int, int, int] | None) -> np.ndarray:
    h, w = img.shape[:2]
    if box is None:
        return img
    x, y, bw, bh = (int(v) for v in box)
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(w, x + bw), min(h, y + bh)
    if x2 - x1 < 8 or y2 - y1 < 8:
        raise ValueError("box is outside the photo or too small")
    return img[y1:y2, x1:x2]


def deskew_rotation(gray: np.ndarray) -> np.ndarray:
    """Rotate so the longest near-horizontal edge (the display frame) is level."""
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 360, threshold=40,
                            minLineLength=int(gray.shape[1] * 0.3), maxLineGap=6)
    if lines is None:
        return gray
    best, best_len = None, 0.0
    for x1, y1, x2, y2 in lines[:, 0]:
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
        length = math.hypot(x2 - x1, y2 - y1)
        if abs(ang) <= 12 and length > best_len:
            best, best_len = ang, length
    if best is None or abs(best) < 0.3:
        return gray
    h, w = gray.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), best, 1.0)
    return cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def preprocess(img_bgr: np.ndarray, box) -> np.ndarray:
    crop = crop_box(img_bgr, box)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    scale = CROP_H / gray.shape[0]
    gray = cv2.resize(gray, (max(16, int(gray.shape[1] * scale)), CROP_H),
                      interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 8)).apply(gray)
    return deskew_rotation(gray)


def binarize(gray: np.ndarray, polarity: str) -> np.ndarray:
    """Foreground = segments. polarity 'dark' = dark digits on light (LCD), 'bright' = LED."""
    src = 255 - gray if polarity == "dark" else gray
    src = cv2.GaussianBlur(src, (3, 3), 0)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (61, 61))
    tophat = cv2.morphologyEx(src, cv2.MORPH_TOPHAT, k)          # local background removed
    otsu, _ = cv2.threshold(tophat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thr = max(otsu, 0.42 * np.percentile(tophat, 99.5), 12)       # ghosts stay below this
    binary = (tophat > thr).astype(np.uint8) * 255
    return cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def _shear(binary: np.ndarray, deg: float) -> np.ndarray:
    h, w = binary.shape
    k = math.tan(math.radians(deg))
    M = np.float32([[1, k, -k * h / 2], [0, 1, 0]])
    return cv2.warpAffine(binary, M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)


def deslant(binary: np.ndarray) -> np.ndarray:
    """Undo italic digits: pick the shear that makes vertical strokes sharpest
    (largest sum of squared column counts)."""
    def score(deg):
        proj = (_shear(binary, deg) > 0).sum(axis=0).astype(np.float64)
        return float((proj ** 2).sum())
    coarse = max(range(-8, 25, 2), key=score)
    fine = max(np.arange(coarse - 1.5, coarse + 1.6, 0.5), key=score)
    return _shear(binary, float(fine)) if abs(fine) > 0.1 else binary


# ---------------------------------------------------------------- segmentation

@dataclass
class Segmentation:
    cells: list[np.ndarray] = field(default_factory=list)   # CELL x CELL float32 in 0..1
    dp_index: int | None = None                              # digits before the decimal point
    boxes: list[tuple[int, int, int, int]] = field(default_factory=list)


def _components(binary: np.ndarray):
    """Returns ([(x1, y1, x2, y2, area, label)], labels) for plausible digit parts."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    h, w = binary.shape
    comps = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < 12:
            continue
        touches = x <= 0 or y <= 0 or x + bw >= w or y + bh >= h
        if touches and (bh > 0.6 * h or bw > 0.5 * w or area < 80):
            continue        # frame edges and specks at the border of the box
        if bw > 0.6 * w or bh > 0.85 * h:
            continue        # wider or taller than any digit: display frame or bezel
        fill = area / float(bw * bh)
        if fill < 0.12 and (bw > 0.2 * w or bh > 0.5 * h):
            continue        # large but hollow: a frame outline
        if (bw < 0.1 * bh and bh > 0.3 * h) or (bh < 0.1 * bw and bw > 0.15 * w):
            continue        # hairline: a frame edge (real segments are much thicker)
        comps.append((int(x), int(y), int(x + bw), int(y + bh), int(area), i))
    return comps, labels


def _text_band(comps, h: int):
    # rows weighted by component area: the digits dominate, small frame bits and specks do not
    rows = np.zeros(h, np.float64)
    inner = [c for c in comps if c[1] > 1 and c[3] < h - 1] or comps
    for c in inner:
        rows[c[1]:c[3]] += c[4]
    occupied = rows > 0.15 * rows.max()
    best, start = (0, 0), None
    for i, v in enumerate(np.append(occupied, False)):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def _find_decimal_points(binary: np.ndarray, top: int, bot: int):
    Hb = bot - top
    for it in (1, 2):
        eroded = cv2.erode(binary, np.ones((3, 3), np.uint8), iterations=it)
        n, _, stats, _ = cv2.connectedComponentsWithStats(eroded, connectivity=8)
        comps = [(int(x), int(y), int(x + w), int(y + h), int(a))
                 for x, y, w, h, a in stats[1:] if a >= 4]
        found = []
        for c in comps:
            x1, y1, x2, y2, a = c
            w, h = x2 - x1, y2 - y1
            if not (w <= 0.25 * Hb and h <= 0.25 * Hb and 0.5 <= w / max(h, 1) <= 2.0):
                continue
            if y2 < bot - 0.2 * Hb or y1 < top + 0.5 * Hb:
                continue                                    # not on the baseline
            if a < 0.5 * w * h:
                continue                                    # not a solid blob
            cx = (x1 + x2) / 2
            if any(o is not c and o[0] <= cx <= o[2] and o[3] <= y1 + 1 and o[3] - o[1] > 0.15 * Hb
                   for o in comps):
                continue                                    # a stroke above it: part of a digit
            found.append((x1 - it, y1 - it, x2 + it, y2 + it, a))
        if found:
            return found
    return []


def _own_mask(labels: np.ndarray, g) -> np.ndarray:
    """Pixels of group g only (its box can overlap pixels of a slanted neighbour)."""
    x1, y1, x2, y2 = g[0], g[1], g[2], g[3]
    return np.isin(labels[y1:y2, x1:x2], list(g[5]))


def _dp_fused_into_digit(labels: np.ndarray, digits: list, Hb: int):
    """A decimal point blurred into a neighbouring digit: pixels in the digit's bottom rows that
    stick out past its upper part and do not continue upwards. Looks right of every digit but the
    last (point after it) and left of every digit but the first (point before it).
    Returns (digit_index, side, x_cut) or None."""
    best = None
    win = 0.72
    for gi, g in enumerate(digits):
        sub = _own_mask(labels, g)
        H = sub.shape[0]
        cols = np.nonzero(sub[: int(0.6 * H)].any(axis=0))[0]
        if cols.size == 0:
            continue
        win_top = int(win * H)
        for side in ("right", "left"):
            if side == "right" and gi == len(digits) - 1:
                continue
            if side == "left" and gi == 0:
                continue
            if side == "right":
                edge = int(cols.max())
                prot = sub[win_top:, edge + 2:]
                off = edge + 2
            else:
                edge = int(cols.min())
                prot = sub[win_top:, :max(edge - 1, 0)]
                off = 0
            ys, xs = np.nonzero(prot)
            if xs.size < 6 or ys.min() == 0:      # touches the window top: a stroke, not a point
                continue
            pw, ph = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
            if 0.04 * Hb <= pw <= 0.3 * Hb and 0.04 * Hb <= ph <= 0.22 * Hb and 0.4 <= pw / ph <= 2.5:
                x_cut = g[0] + (off + int(xs.min()) - 1 if side == "right" else off + int(xs.max()) + 1)
                if best is None or xs.size > best[3]:
                    best = (gi, side, x_cut, xs.size)
    return best[:3] if best else None


def _group(rest):
    """Group segments into digits: a piece joins the digit on its left only if they overlap
    substantially (segments of one digit share an x-range; neighbours barely do)."""
    rest = sorted(rest, key=lambda c: c[0])
    groups: list[list] = []
    for x1, y1, x2, y2, a, lab in rest:
        if groups:
            g = groups[-1]
            overlap = g[2] - x1
            narrower = max(min(x2 - x1, g[2] - g[0]), 1)
            if overlap > 0 and overlap >= 0.25 * narrower:
                g[0], g[1], g[2], g[3] = min(g[0], x1), min(g[1], y1), max(g[2], x2), max(g[3], y2)
                g[4] += a
                g[5].add(lab)
                continue
        groups.append([x1, y1, x2, y2, a, {lab}])
    return groups


def _digit_width(groups: list, Hb: int) -> float:
    """Typical width of a full digit; narrow "1"s and glued pairs do not count."""
    tall = [g[2] - g[0] for g in groups
            if g[3] - g[1] >= 0.6 * Hb and 0.35 * Hb <= g[2] - g[0] <= 0.75 * Hb]
    return float(np.median(tall)) if tall else 0.55 * Hb


def _split_wide(groups: list, labels: np.ndarray, Hb: int) -> list:
    """Digits glued together (LED glow, a bridging decimal point) form one wide group.
    Split it at the emptiest columns into as many digit-wide parts as fit."""
    w_ref = _digit_width(groups, Hb)
    out = []
    for g in groups:
        w = g[2] - g[0]
        tall = g[3] - g[1] >= 0.6 * Hb
        k = max(2, int(round(w / w_ref))) if tall and w >= 1.35 * w_ref else 1
        if k < 2:
            out.append(g)
            continue
        proj = _own_mask(labels, g).sum(axis=0).astype(np.float32)
        cuts, lo = [], 0
        for j in range(1, k):
            centre = int(j * w / k)
            a = max(lo + int(0.2 * w_ref), centre - int(0.45 * w_ref))
            b = min(w - int(0.2 * w_ref), centre + int(0.45 * w_ref))
            if b <= a:
                break
            c = a + int(np.argmin(proj[a:b]))
            if proj[c] > 0.3 * proj.max():
                continue                  # no thin bridge here: one wide digit, not two glued
            cuts.append(c)
            lo = c
        edges = [0] + cuts + [w]
        own = _own_mask(labels, g)
        H = own.shape[0]
        for e1, e2 in zip(edges[:-1], edges[1:]):
            part = [g[0] + e1, g[1], g[0] + e2, g[3], g[4], set(g[5])]
            if e1 > 0:
                ys = np.nonzero(own[:, e1])[0]
                if ys.size and ys.min() >= 0.7 * H:
                    part.append("dp_before")          # the bridge was a point on the baseline
            sub = _own_mask(labels, part)
            rows = np.nonzero(sub.any(axis=1))[0]
            cols = np.nonzero(sub.any(axis=0))[0]
            if rows.size:
                part[0], part[2] = part[0] + int(cols.min()), part[0] + int(cols.max()) + 1
                part[1], part[3] = g[1] + int(rows.min()), g[1] + int(rows.max()) + 1
                out.append(part)
    return out


def _merge_narrow(groups: list, Hb: int) -> list:
    """Rejoin a digit that came apart into two narrow, touching tall pieces. A real "1" is drawn
    at the right of its cell, so it is never this close to the digit before it."""
    w_ref = _digit_width(groups, Hb)
    out: list = []
    for g in groups:
        if out:
            p = out[-1]
            both_tall = min(p[3] - p[1], g[3] - g[1]) >= 0.45 * Hb
            gap = g[0] - p[2]
            narrow = min(p[2] - p[0], g[2] - g[0]) < 0.5 * w_ref
            if both_tall and narrow and gap < 0.06 * Hb and g[2] - p[0] <= 1.2 * w_ref:
                p[0], p[1], p[2], p[3] = min(p[0], g[0]), min(p[1], g[1]), max(p[2], g[2]), max(p[3], g[3])
                p[4] += g[4]
                p[5] |= g[5]
                continue
        out.append(g)
    return out


def _digit_groups(comps, labels: np.ndarray, top: int, bot: int, Hb: int):
    h, w = labels.shape
    rest = [c for c in comps if c[3] > top and c[1] < bot]        # inside the text band
    groups = _merge_narrow(_split_wide(_group(rest), labels, Hb), Hb)
    w_ref = _digit_width(groups, Hb)
    digits = [g for g in groups if (g[3] - g[1]) >= 0.6 * Hb and (g[2] - g[0]) >= 0.18 * w_ref
              and g[1] > 1 and g[3] < h - 1 and g[0] > 1 and g[2] < w - 1]   # not the bezel
    # all digits sit on one (possibly slightly tilted) line: fit tops and bottoms against x and
    # drop the worst outlier (a bezel edge, a smudge) until everything left fits
    while len(digits) >= 3:
        xc = np.array([(g[0] + g[2]) / 2 for g in digits])
        tops, bots = np.array([g[1] for g in digits]), np.array([g[3] for g in digits])
        loo = len(digits) >= 4              # enough digits: judge each against the others' line
        tol = (0.3 if loo else 0.2) * float(np.median(bots - tops))
        err = np.zeros(len(digits))
        for i in range(len(digits)):
            keep = (np.arange(len(digits)) != i) if loo else np.ones(len(digits), bool)
            ft, fb = np.polyfit(xc[keep], tops[keep], 1), np.polyfit(xc[keep], bots[keep], 1)
            err[i] = max(abs(tops[i] - np.polyval(ft, xc[i])), abs(bots[i] - np.polyval(fb, xc[i])))
        worst = int(np.argmax(err))
        if err[worst] <= tol:
            break
        digits = digits[:worst] + digits[worst + 1:]
    return groups, digits


def _shrink_to_pixels(binary: np.ndarray, labels: np.ndarray, g) -> None:
    sub = (binary[g[1]:g[3], g[0]:g[2]] > 0) & _own_mask(labels, g)
    cols = np.nonzero(sub.any(axis=0))[0]
    if cols.size:
        g[0], g[2] = g[0] + int(cols.min()), g[0] + int(cols.max()) + 1


def segment(gray: np.ndarray, polarity: str, debug: dict | None = None) -> Segmentation | None:
    binary = deslant(binarize(gray, polarity))
    comps, labels = _components(binary)
    if debug is not None:
        debug.update(binary=binary, comps=comps)
    if not comps:
        return None
    top, bot = _text_band(comps, binary.shape[0])
    Hb = bot - top
    if Hb < 15:
        return None
    # decimal point: a small, roughly round blob on the baseline with nothing above its centre.
    # It often touches the digit before it once blurred, so look for it after eroding thin
    # bridges, then erase it from the image before grouping digits.
    dps = _find_decimal_points(binary, top, bot)
    if dps:
        # a real point sits between digits or at a digit's edge, never in a digit's middle
        # (that is the bottom segment of a 5, 6 or 3 cut loose by the erosion)
        _, pre = _digit_groups(comps, labels, top, bot, Hb)
        def inside(d):
            cx = (d[0] + d[2]) / 2
            return any(g[0] + 0.25 * (g[2] - g[0]) < cx < g[2] - 0.25 * (g[2] - g[0]) for g in pre)
        dps = [d for d in dps if not inside(d)]
    if dps:
        binary = binary.copy()
        for x1, y1, x2, y2, _ in dps:
            binary[max(0, y1 - 3):y2 + 3, max(0, x1 - 3):x2 + 3] = 0
        comps, labels = _components(binary)
    groups, digits = _digit_groups(comps, labels, top, bot, Hb)
    if debug is not None:
        debug.update(band=(top, bot), dps=dps, groups=groups, digits=digits)
    if not digits:
        return None

    first_x, last_x = digits[0][0], digits[-1][2]
    dps = [d for d in dps if first_x < (d[0] + d[2]) / 2 < last_x]
    dp_index = None
    if dps:
        dp = max(dps, key=lambda d: d[4])
        cx = (dp[0] + dp[2]) / 2
        dp_index = sum(1 for g in digits if (g[0] + g[2]) / 2 < cx)
    if dp_index is None:
        # a point that survived as its own small group: short, on the baseline, between digits
        w_ref = _digit_width(groups, Hb)
        d_bot = float(np.median([g[3] for g in digits]))
        h_dig = float(np.median([g[3] - g[1] for g in digits]))
        small = [g for g in groups if g not in digits
                 and g[3] - g[1] <= 0.3 * h_dig and g[2] - g[0] <= 0.6 * w_ref
                 and abs(g[3] - d_bot) <= 0.15 * h_dig
                 and first_x < (g[0] + g[2]) / 2 < last_x]
        if small:
            dp = max(small, key=lambda g: g[4])
            cx = (dp[0] + dp[2]) / 2
            dp_index = sum(1 for g in digits if (g[0] + g[2]) / 2 < cx)
    if dp_index is None:
        glued = [i for i, g in enumerate(digits) if i > 0 and len(g) > 6 and g[6] == "dp_before"]
        if glued:
            dp_index = glued[0]
    if dp_index is None and len(digits) >= 2:
        # a point hanging just below one digit and joined to it
        h_dig = float(np.median([g[3] - g[1] for g in digits]))
        bots = [g[3] for g in digits]
        for gi, g in enumerate(digits):
            others = bots[:gi] + bots[gi + 1:]
            if g[3] - np.median(others) < 0.05 * h_dig:
                continue
            base = int(np.median(others)) + 1 - g[1]          # rows below the other digits
            sub = _own_mask(labels, g)[max(base, 0):]
            ys, xs = np.nonzero(sub)
            if xs.size < 6:
                continue
            if xs.max() - xs.min() > 0.4 * (g[2] - g[0]):
                continue                                  # a wide bottom: just a lower digit
            right = (xs.mean() / (g[2] - g[0])) > 0.5
            idx = gi + 1 if right else gi
            if 0 < idx < len(digits):
                dp_index = idx
                break
    if dp_index is None:
        fused = _dp_fused_into_digit(labels, digits, Hb)
        if fused:
            gi, side, x_cut = fused
            g = digits[gi]
            binary = binary.copy()
            y_cut = g[1] + int(0.72 * (g[3] - g[1]))
            own = np.isin(labels[y_cut:g[3], :], list(g[5]))
            if side == "right":
                own[:, :x_cut] = False
                dp_index = gi + 1
            else:
                own[:, x_cut:] = False
                dp_index = gi
            binary[y_cut:g[3], :][own] = 0
            _shrink_to_pixels(binary, labels, g)
    if debug is not None:
        debug.update(dp_index=dp_index)

    widths = sorted(g[2] - g[0] for g in digits)
    w_digit = int(np.median([w for w in widths if w >= 0.6 * widths[-1]]))

    seg = Segmentation()
    d_top = min(g[1] for g in digits)
    d_bot = max(g[3] for g in digits)
    h_img, w_img = binary.shape
    for g in digits:
        x2 = g[2]
        x1 = g[0] if g[2] - g[0] >= 0.6 * w_digit else x2 - w_digit    # narrow "1": right-aligned
        x1 = max(0, x1 - 2)
        xe = min(w_img, x2 + 2)
        ya, yb = max(0, d_top - 2), min(h_img, d_bot + 2)
        own = np.isin(labels[ya:yb, x1:xe], list(g[5]))
        cell = np.where(own, binary[ya:yb, x1:xe], 0).astype(np.uint8)   # this digit's pixels only
        seg.cells.append(_to_cell(cell))
        seg.boxes.append((x1, d_top, x2, d_bot))
    seg.dp_index = dp_index
    return seg


def _to_cell(patch: np.ndarray) -> np.ndarray:
    h, w = patch.shape
    side = max(h, w)
    canvas = np.zeros((side, side), np.uint8)
    canvas[(side - h) // 2:(side - h) // 2 + h, (side - w) // 2:(side - w) // 2 + w] = patch
    cell = cv2.resize(canvas, (CELL, CELL), interpolation=cv2.INTER_AREA)
    return cell.astype(np.float32) / 255.0


# ---------------------------------------------------------------- reader A (CNN)

_net = None
_net_lock = threading.Lock()


def classify(cells: list[np.ndarray]) -> tuple[list[int], list[float]]:
    """Run the digit CNN (trained by ml/scale_ocr/train_7seg.py, saved with paddle.jit.save)."""
    global _net
    import paddle
    x = np.stack(cells)[:, None].astype(np.float32)
    with _net_lock:
        # paddle's dynamic-graph mode is per thread; the API answers each request on a worker
        # thread that may not have it switched on (the second request used to fail here)
        paddle.disable_static()
        if _net is None:
            _net = paddle.jit.load(MODEL_PATH)
            _net.eval()
        with paddle.no_grad():
            logits = _net(paddle.to_tensor(x)).numpy()
    e = np.exp(logits - logits.max(axis=1, keepdims=True))
    p = e / e.sum(axis=1, keepdims=True)
    return p.argmax(axis=1).tolist(), p.max(axis=1).tolist()


def read_a(gray: np.ndarray) -> tuple[str | None, float]:
    """Try both polarities; prefer a well-formed reading, then the higher confidence."""
    best: tuple[bool, float, str | None] = (False, 0.0, None)
    for polarity in ("dark", "bright"):
        seg = segment(gray, polarity)
        if seg is None or not seg.cells:
            continue
        digits, probs = classify(seg.cells)
        s = "".join(str(d) for d in digits)
        if seg.dp_index is not None and 0 < seg.dp_index < len(s):
            s = s[:seg.dp_index] + "." + s[seg.dp_index:]
        cand = (bool(WEIGHT_RE.match(s)), float(min(probs)), s)
        if cand[:2] > best[:2]:
            best = cand
    return best[2], best[1]


# ---------------------------------------------------------------- reader B (PaddleOCR)

_ocr = None
_ocr_lock = threading.Lock()
PADDLE_REC_MODEL = os.environ.get("PADDLE_REC_MODEL", "en_PP-OCRv4_mobile_rec")


def _paddle():
    global _ocr
    with _ocr_lock:
        if _ocr is None:
            from paddleocr import TextRecognition
            _ocr = TextRecognition(model_name=PADDLE_REC_MODEL)
    return _ocr


def _b_views(gray: np.ndarray) -> list[np.ndarray]:
    """Three views of the crop for PaddleOCR: as is, half size, and upright (italic removed,
    dark digits on light). Reader B picks its own polarity; it does not use reader A's."""
    pol = "bright" if float(np.median(gray)) < 110 else "dark"
    b = binarize(gray, pol)
    def score(a):
        p = (_shear(b, a) > 0).sum(axis=0).astype(np.float64)
        return float((p ** 2).sum())
    ang = max(range(-8, 25, 2), key=score)
    ink = gray if pol == "bright" else 255 - gray
    upright = 255 - _shear(ink, float(ang))
    half = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    return [cv2.cvtColor(v, cv2.COLOR_GRAY2BGR) for v in (gray, half, upright)]


def read_b_all(gray: np.ndarray) -> list[tuple[str, float]]:
    """PaddleOCR reading of every view, normalised; empty readings dropped."""
    try:
        res = list(_paddle().predict(input=_b_views(gray)))
    except Exception:
        log.exception("PaddleOCR failed")
        return []
    out = []
    for r in res:
        text = normalise(r.get("rec_text", ""))
        if text:
            out.append((text, float(r.get("rec_score", 0.0))))
    return out


def read_b(gray: np.ndarray) -> tuple[str | None, float]:
    """Reader B's single best guess: a well-formed reading first, then the higher score."""
    cands = read_b_all(gray)
    if not cands:
        return None, 0.0
    best = max(cands, key=lambda c: (bool(WEIGHT_RE.match(c[0])), c[1]))
    return best


# ---------------------------------------------------------------- agreement

def normalise(s: str | None) -> str:
    if not s:
        return ""
    s = s.strip().lower()
    s = re.sub(r"(grams?|gms?|ct|g)\s*$", "", s)
    s = s.translate(str.maketrans({"o": "0", "l": "1", "i": "1", "|": "1", ",": "."}))
    s = re.sub(r"[^0-9.]", "", s).strip(".")          # a stray dot from the unit label or bezel
    return re.sub(r"^0+(?=\d)", "", s)                  # a weight has no leading zeros: 033.52 -> 33.52


def to_mg(reading: str) -> int:
    return int(Decimal(reading) * 1000)


@dataclass
class Reading:
    reading_g: str | None
    reader_a: str | None
    reader_b: str | None
    agreed: bool
    confidence: float
    crop: np.ndarray

    def as_dict(self) -> dict:
        return {"reading_g": self.reading_g, "reader_a": self.reader_a, "reader_b": self.reader_b,
                "agreed": self.agreed, "confidence": round(self.confidence, 3)}


def read(img_bgr: np.ndarray, box=None, use_b: bool = True) -> Reading:
    gray = preprocess(img_bgr, box)
    a, ca = read_a(gray)
    a = normalise(a) or None
    # reader B reads three views of the crop; the readers agree when A's reading is well-formed
    # and equals what B read in at least one view
    b_all = read_b_all(gray) if use_b else []
    match = [c for c in b_all if a and c[0] == a]
    if match:
        b, cb = max(match, key=lambda c: c[1])
    elif b_all:
        b, cb = max(b_all, key=lambda c: (bool(WEIGHT_RE.match(c[0])), c[1]))
    else:
        b, cb = None, 0.0
    agreed = bool(a and b and a == b and WEIGHT_RE.match(a))
    conf = min(ca, cb) if agreed else max(ca, cb)
    return Reading(reading_g=a if agreed else None, reader_a=a, reader_b=b, agreed=agreed,
                   confidence=conf, crop=gray)


def decode_image(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("not a readable image")
    return img
