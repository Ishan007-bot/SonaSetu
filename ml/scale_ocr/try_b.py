"""Compare inputs for reader B (PaddleOCR) on the synthetic eval set.

    docker compose exec api python -m ml.scale_ocr.try_b
"""
import collections

import cv2
import numpy as np

from app.ml import scale_reader as sr
from ml.scale_ocr import dataset


def clean(s):
    s = sr.normalise(s)
    return s.strip(".")


_models = {}


def ocr(img, model="en_PP-OCRv4_mobile_rec"):
    if model not in _models:
        from paddleocr import TextRecognition
        _models[model] = TextRecognition(model_name=model)
    r = list(_models[model].predict(input=img))
    if not r:
        return "", 0.0
    return r[0].get("rec_text", ""), float(r[0].get("rec_score", 0.0))


def _deslant_gray(gray, pol):
    b = sr.binarize(gray, pol)
    def score(a):
        p = (sr._shear(b, a) > 0).sum(axis=0).astype(np.float64)
        return float((p ** 2).sum())
    a = max(np.arange(-8, 25, 1.0), key=score)
    return sr._shear(gray if pol == "bright" else 255 - gray, a)


def variants(gray):
    yield "gray", cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    big = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    yield "gray-half", cv2.cvtColor(big, cv2.COLOR_GRAY2BGR)
    for pol in ("dark", "bright"):
        ds = _deslant_gray(gray, pol)
        yield f"deslant-{pol}", cv2.cvtColor(255 - ds, cv2.COLOR_GRAY2BGR)
    yield "v5-gray", ("PP-OCRv5_mobile_rec", cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))


def main():
    samples = dataset.load(dataset.SYNTH_EVAL)
    ok = collections.Counter()
    best_ok = 0
    for s in samples:
        gray = sr.preprocess(cv2.imread(s.path), s.box)
        outs = {}
        for name, img in variants(gray):
            t, sc = ocr(img[1], img[0]) if isinstance(img, tuple) else ocr(img)
            outs[name] = (clean(t), sc)
            ok[name] += clean(t) == s.reading
        # pick: well-formed upright reading with the best score, else gray
        cands = [(bool(sr.WEIGHT_RE.match(v[0])), v[1], v[0]) for k, v in outs.items() if k.startswith("deslant")]
        pick = max(cands)[2] if cands else outs["gray"][0]
        best_ok += pick == s.reading
    n = len(samples)
    for k, v in ok.items():
        print(f"{k:12s} {v / n:.0%}")
    print(f"{'pick-deslant':12s} {best_ok / n:.0%}")


if __name__ == "__main__":
    main()
