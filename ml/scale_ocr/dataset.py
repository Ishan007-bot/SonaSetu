"""Labelled scale photos.

A set is a folder with images and a labels.csv:
    path,reading,scale_model,box_x,box_y,box_w,box_h
    img_0001.jpg,19.907,pocket-0.001g,412,300,820,260
`path` is relative to the folder. The box (the display, like the app's guide box) is optional;
without it the whole photo is used, so photograph the display filling the frame.

Real photos go in data/collected/scale/ (git-ignored). They are split 70/15/15 by
scale_model so the same scale never appears in both training and test (build.md 6.1).
"""
from __future__ import annotations

import csv
import hashlib
import os
from dataclasses import dataclass

COLLECTED = "data/collected/scale"
SYNTH_EVAL = "data/synth/scale_eval"


@dataclass
class Sample:
    path: str
    reading: str
    scale_model: str
    box: tuple[int, int, int, int] | None


def load(folder: str) -> list[Sample]:
    labels = os.path.join(folder, "labels.csv")
    if not os.path.exists(labels):
        return []
    out = []
    with open(labels, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            box = None
            if row.get("box_w"):
                box = tuple(int(float(row[k])) for k in ("box_x", "box_y", "box_w", "box_h"))
            out.append(Sample(os.path.join(folder, row["path"]), row["reading"].strip(),
                              row.get("scale_model", "unknown").strip(), box))
    return out


def split_of(scale_model: str) -> str:
    """Deterministic 70/15/15 split by scale model."""
    h = int(hashlib.sha256(scale_model.encode()).hexdigest(), 16) % 100
    return "train" if h < 70 else "val" if h < 85 else "test"


def write(folder: str, rows: list[dict]) -> None:
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "labels.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["path", "reading", "scale_model", "box_x", "box_y", "box_w", "box_h"])
        w.writeheader()
        w.writerows(rows)
