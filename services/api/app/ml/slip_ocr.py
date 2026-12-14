"""Refiner slip OCR (build.md 6.3; M10).

PaddleOCR detection + recognition -> text lines with positions (top to bottom, then left to right) -> the Slip Reader
agent extracts the fields (app/agents/slip_reader.py) -> code validates them (app/domain/allocation.py).

The recognition model is the one reader B already uses for scale displays (en_PP-OCRv4_mobile_rec), with the
mobile detector; both are small and run on the CPU.
"""
from __future__ import annotations

import logging
import os
import hashlib
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

log = logging.getLogger(__name__)
DET_MODEL = os.environ.get("PADDLE_DET_MODEL", "PP-OCRv4_mobile_det")
REC_MODEL = os.environ.get("PADDLE_REC_MODEL", "en_PP-OCRv4_mobile_rec")
MAX_SIDE = 1600

_ocr = None
# Paddle keeps per-thread inference state (oneDNN caches): a predictor built on one thread and then run from FastAPI's
# rotating threadpool workers throws a bare std::exception now and then. Every slip OCR call, the model load
# included, therefore runs on this one worker thread; it also serialises the calls (the CPU is the limit anyway).
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="slip-ocr")


def _engine():
    """Only ever called on the worker thread."""
    global _ocr
    if _ocr is None:
        from paddleocr import PaddleOCR
        _ocr = PaddleOCR(text_detection_model_name=DET_MODEL, text_recognition_model_name=REC_MODEL,
                         use_doc_orientation_classify=False, use_doc_unwarping=False,
                         use_textline_orientation=False)
    return _ocr


def _predict(img: np.ndarray) -> list:
    global _ocr
    try:
        return list(_engine().predict(img))
    except RuntimeError:
        # Belt and braces: if the predictor still fails, a freshly built one reads the same image fine.
        log.warning("slip OCR failed; rebuilding the engine and retrying once", exc_info=True)
        _ocr = None
        return list(_engine().predict(img))


_cache: OrderedDict[str, dict] = OrderedDict()    # sha256 of the photo -> its reading (retries, the ready samples)
CACHE_SIZE = 32


def warm_up(paths: list | None = None) -> None:
    """Load the models off the request path (called at API start) and read the ready sample slips into the cache,
    so the demo's hero slip waits only for the Slip Reader agent."""
    try:
        _worker.submit(_predict, np.full((64, 256, 3), 255, np.uint8)).result()
        for p in paths or []:
            read_lines(open(p, "rb").read())
        log.warning("slip OCR warmed up (%d sample slips cached)", len(paths or []))
    except Exception:                                    # noqa: BLE001 - the first real slip will try again
        log.warning("slip OCR warm-up failed", exc_info=True)


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("not an image")
    h, w = img.shape[:2]
    s = MAX_SIDE / max(h, w)
    if s < 1:
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return img


def read_lines(data: bytes) -> dict:
    """{lines: [{text, conf, box: [x, y, w, h] in 0..1}], ms, size}. Lines are grouped into rows by height."""
    key = hashlib.sha256(data).hexdigest()
    if key in _cache:
        _cache.move_to_end(key)
        return {**_cache[key], "ms": 0, "cached": True}
    img = _decode(data)
    H, W = img.shape[:2]
    t0 = time.perf_counter()
    res = _worker.submit(_predict, img).result()
    r = res[0] if res else {}
    texts, scores = r.get("rec_texts", []) or [], r.get("rec_scores", []) or []
    boxes = r.get("rec_boxes")
    if boxes is None or len(boxes) != len(texts):
        polys = r.get("rec_polys", []) or []
        boxes = [[float(np.min(p[:, 0])), float(np.min(p[:, 1])), float(np.max(p[:, 0])), float(np.max(p[:, 1]))]
                 for p in (np.asarray(p) for p in polys)]
    lines = []
    for t, s, b in zip(texts, scores, boxes):
        x0, y0, x1, y1 = (float(v) for v in b)
        if not str(t).strip():
            continue
        lines.append({"text": str(t).strip(), "conf": round(float(s), 3),
                      "box": [round(x0 / W, 4), round(y0 / H, 4), round((x1 - x0) / W, 4), round((y1 - y0) / H, 4)]})
    out = {"lines": order_lines(lines), "ms": int((time.perf_counter() - t0) * 1000), "size": [W, H]}
    _cache[key] = out
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
    return out


def order_lines(lines: list[dict]) -> list[dict]:
    """Reading order: rows (boxes whose vertical centres are close), each row left to right."""
    lines = sorted(lines, key=lambda l: l["box"][1] + l["box"][3] / 2)
    rows: list[list[dict]] = []
    for l in lines:
        cy, h = l["box"][1] + l["box"][3] / 2, l["box"][3]
        if rows:
            last = rows[-1]
            ly = sum(x["box"][1] + x["box"][3] / 2 for x in last) / len(last)
            if abs(cy - ly) < 0.6 * max(h, min(x["box"][3] for x in last)):
                last.append(l)
                continue
        rows.append([l])
    out = []
    for i, row in enumerate(rows):
        for l in sorted(row, key=lambda x: x["box"][0]):
            out.append({**l, "row": i})
    return out


def as_text(lines: list[dict]) -> str:
    """One text line per row, cells separated by ' | ' (what the fallback parser and the eval read)."""
    rows: dict[int, list[str]] = {}
    for l in lines:
        rows.setdefault(l.get("row", 0), []).append(l["text"])
    return "\n".join(" | ".join(v) for _, v in sorted(rows.items()))
