"""Diagnostic: how often segmentation finds the right digit cells and decimal point.

    docker compose exec api python -m ml.scale_ocr.check_segmentation --n 300

The CNN can only be as good as this step, so check it before training.
"""
import argparse
import collections

import cv2
import numpy as np

from app.ml import scale_reader as sr
from ml.scale_ocr import render


def overlay(gray: np.ndarray, dbg: dict) -> np.ndarray:
    """Top: the photo crop. Bottom: binary with grey = components, yellow = band,
    blue = groups, green = digit groups, red = decimal point candidates."""
    b = dbg.get("binary", np.zeros_like(gray))
    vis = cv2.cvtColor(b // 2, cv2.COLOR_GRAY2BGR)
    for x1, y1, x2, y2, *_ in dbg.get("comps", []):
        cv2.rectangle(vis, (x1, y1), (x2, y2), (160, 160, 160), 1)
    if "band" in dbg:
        t, bt = dbg["band"]
        cv2.line(vis, (0, t), (vis.shape[1], t), (0, 255, 255), 1)
        cv2.line(vis, (0, bt), (vis.shape[1], bt), (0, 255, 255), 1)
    for g in dbg.get("groups", []):
        cv2.rectangle(vis, (g[0], g[1]), (g[2], g[3]), (255, 120, 0), 2)
    for g in dbg.get("digits", []):
        cv2.rectangle(vis, (g[0], g[1]), (g[2], g[3]), (0, 220, 0), 2)
    for d in dbg.get("dps", []):
        cv2.rectangle(vis, (d[0], d[1]), (d[2], d[3]), (0, 0, 255), 2)
    return np.vstack([cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), vis])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--dump", type=int, default=0, help="save this many failures to data/synth/seg_fail_*.png")
    ap.add_argument("--only", default="", help="dump only failures whose reason starts with this")
    ap.add_argument("-v", action="store_true", help="print groups and digits of dumped failures")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    count_ok = dp_ok = dumped = 0
    fails = collections.Counter()
    for i in range(args.n):
        st = render.random_style(rng)
        img, box, text = render.render_photo(rng, style=st, hard=i % 3 == 0)
        gray = sr.preprocess(img, box)
        pol = "dark" if st.kind == "lcd" else "bright"
        dbg: dict = {}
        seg = sr.segment(gray, pol, debug=dbg)
        digits = text.replace(".", "")
        why = None
        if seg is None:
            why = "nothing found"
        elif len(seg.cells) != len(digits):
            why = f"cells {len(seg.cells) - len(digits):+d}"
        elif seg.dp_index != text.index("."):
            count_ok += 1
            why = "decimal point"
        else:
            count_ok += 1
            dp_ok += 1
        if why:
            fails[(why, st.kind)] += 1
            if dumped < args.dump and why.startswith(args.only):
                cv2.imwrite(f"data/synth/seg_fail_{dumped}.png", overlay(gray, dbg))
                print(f"seg_fail_{dumped}: truth {text}, {why}, {st.kind}")
                if args.v:
                    print("   band", dbg.get("band"), "dps", [d[:4] for d in dbg.get("dps", [])])
                    print("   groups", [(g[0], g[1], g[2], g[3], g[2] - g[0]) for g in dbg.get("groups", [])])
                    print("   digits", [(g[0], g[2], g[2] - g[0]) for g in dbg.get("digits", [])])
                dumped += 1
    print(f"cell count right: {count_ok / args.n:.1%}   count + decimal point right: {dp_ok / args.n:.1%}")
    for (why, kind), c in fails.most_common():
        print(f"  {c:4d}  {why:15s} {kind}")


if __name__ == "__main__":
    main()
