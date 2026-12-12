"""Train the seven-segment digit CNN (about 44k parameters) and save it for the API.

    docker compose exec api python -m ml.scale_ocr.train_7seg

Uses PaddlePaddle, which the API image already ships for reader B, so no extra framework.
Cells are cut by the same segmentation the API uses (app.ml.scale_reader.segment), so training
matches inference exactly. Sources: synthetic renders (ml/scale_ocr/render.py) plus the train
split of real photos in data/collected/scale/ when they exist.
"""
from __future__ import annotations

import argparse
import os
import time

import cv2
import numpy as np
import paddle
import paddle.nn.functional as F
from paddle import nn

from app.ml import scale_reader as sr
from ml.scale_ocr import dataset, render


class SevenSegNet(nn.Layer):
    def __init__(self):
        super().__init__()

        def block(i, o):
            return nn.Sequential(nn.Conv2D(i, o, 3, padding=1), nn.BatchNorm2D(o), nn.ReLU(), nn.MaxPool2D(2))
        self.features = nn.Sequential(block(1, 16), block(16, 32), block(32, 48))   # 32 -> 4
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.2), nn.Linear(48 * 16, 32), nn.ReLU(),
                                  nn.Linear(32, 10))

    def forward(self, x):
        return self.head(self.features(x))


def cells_from(img, box, text, polarity) -> list[tuple[np.ndarray, int]]:
    gray = sr.preprocess(img, box)
    seg = sr.segment(gray, polarity)
    digits = text.replace(".", "")
    if seg is None or len(seg.cells) != len(digits):
        return []
    return [(c, int(d)) for c, d in zip(seg.cells, digits)]


def synthetic_cells(n: int, seed: int):
    rng = np.random.default_rng(seed)
    out, ok = [], 0
    for _ in range(n):
        st = render.random_style(rng)
        img, box, text = render.render_photo(rng, style=st, hard=rng.random() < 0.3)
        got = cells_from(img, box, text, "dark" if st.kind == "lcd" else "bright")
        ok += bool(got)
        out += got
    return out, ok / n


def real_cells():
    out = []
    for s in dataset.load(dataset.COLLECTED):
        if dataset.split_of(s.scale_model) != "train":
            continue
        img = cv2.imread(s.path)
        if img is None:
            continue
        for pol in ("dark", "bright"):
            got = cells_from(img, s.box, s.reading, pol)
            if got:
                out += got
                break
    return out


def augment(x: paddle.Tensor) -> paddle.Tensor:
    """Small shifts and stroke-width changes, applied on the fly."""
    dy, dx = np.random.randint(-2, 3, 2)
    x = paddle.roll(x, shifts=[int(dy), int(dx)], axis=[2, 3])
    r = np.random.rand()
    if r < 0.2:
        x = F.max_pool2d(x, 3, 1, 1)            # thicker strokes
    elif r < 0.4:
        x = -F.max_pool2d(-x, 3, 1, 1)          # thinner strokes
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photos", type=int, default=6000, help="synthetic photos to render")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default=sr.MODEL_PATH)
    args = ap.parse_args()
    paddle.seed(args.seed)
    np.random.seed(args.seed)

    t0 = time.time()
    synth, seg_rate = synthetic_cells(args.photos, args.seed)
    real = real_cells()
    print(f"cells: {len(synth)} synthetic (segmentation ok on {seg_rate:.1%} of photos), "
          f"{len(real)} real; {time.time() - t0:.0f}s", flush=True)
    data = synth + real * 5          # real photos are rarer and more valuable
    X = np.stack([c for c, _ in data])[:, None].astype(np.float32)
    y = np.array([d for _, d in data], np.int64)
    perm = np.random.permutation(len(y))
    n_val = len(y) // 10
    Xv, yv = paddle.to_tensor(X[perm[:n_val]]), paddle.to_tensor(y[perm[:n_val]])
    Xt, yt = X[perm[n_val:]], y[perm[n_val:]]

    model = SevenSegNet()
    print(f"parameters: {sum(int(np.prod(p.shape)) for p in model.parameters()):,}", flush=True)
    steps = args.epochs * (len(yt) // 128 + 1)
    sched = paddle.optimizer.lr.OneCycleLR(max_learning_rate=3e-3, total_steps=steps)
    opt = paddle.optimizer.AdamW(learning_rate=sched, parameters=model.parameters(), weight_decay=1e-4)
    for ep in range(args.epochs):
        model.train()
        idx = np.random.permutation(len(yt))
        for i in range(0, len(yt), 128):
            b = idx[i:i + 128]
            xb, yb = paddle.to_tensor(Xt[b]), paddle.to_tensor(yt[b])
            loss = F.cross_entropy(model(augment(xb)), yb)
            loss.backward()
            opt.step()
            opt.clear_grad()
            sched.step()
        model.eval()
        with paddle.no_grad():
            acc = float((model(Xv).argmax(1) == yv).astype("float32").mean())
        print(f"epoch {ep + 1}: loss {float(loss):.3f}  val cell accuracy {acc:.4f}", flush=True)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    paddle.jit.save(model, args.out,
                    input_spec=[paddle.static.InputSpec([None, 1, sr.CELL, sr.CELL], "float32", name="cells")])
    size = sum(os.path.getsize(os.path.join(os.path.dirname(args.out), f))
               for f in os.listdir(os.path.dirname(args.out)) if f.startswith(os.path.basename(args.out)))
    print(f"saved {args.out}.* ({size / 1024:.0f} KB)", flush=True)


if __name__ == "__main__":
    main()
