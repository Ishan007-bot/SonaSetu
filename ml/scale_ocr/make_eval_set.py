"""Render the 100-photo synthetic evaluation set into data/synth/scale_eval/.

    docker compose exec api python -m ml.scale_ocr.make_eval_set

Uses a seed the trainer never uses, and half the photos use the harder settings
(stronger glare, angle, blur, noise and JPEG). Real photos replace this set as soon
as data/collected/scale/labels.csv exists.
"""
import argparse
import os

import cv2
import numpy as np

from ml.scale_ocr import dataset, render


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default=dataset.SYNTH_EVAL)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    os.makedirs(args.out, exist_ok=True)
    rows = []
    for i in range(args.n):
        st = render.random_style(rng)
        img, (x, y, w, h), text = render.render_photo(rng, style=st, hard=i % 2 == 1)
        name = f"scale_{i:03d}.jpg"
        cv2.imwrite(os.path.join(args.out, name), img)
        rows.append({"path": name, "reading": text, "scale_model": f"synthetic-{st.kind}",
                     "box_x": x, "box_y": y, "box_w": w, "box_h": h})
    dataset.write(args.out, rows)
    print(f"wrote {len(rows)} photos to {args.out}")


if __name__ == "__main__":
    main()
