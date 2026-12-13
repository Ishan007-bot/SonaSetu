"""A demo photo for Issue gold: a scale showing a weight, with the order card's QR code beside it.

Use it when there is no real scale at hand (demo, end-to-end test):
    docker compose exec api python -m data.synth.issue_photo --code A-1043 --reading 12.345
Writes data/synth/issue_photos/<code>.jpg. Every such photo is synthetic.
`--new-draft` first creates a fresh draft order for the test-bench shop (never the demo shop) (used by the camera E2E test)
and prints "<code> <path>".
"""
import argparse
import os
import secrets
import uuid

import cv2
import numpy as np
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Order
from app.routers.orders import _next_code
from data.synth.test_bench import KARIGAR_ID, SHOP_ID
from ml.scale_ocr import render

OUT_DIR = "data/synth/issue_photos"


def qr_card(token: str, code: str, size: int) -> np.ndarray:
    qr = cv2.QRCodeEncoder.create().encode(token)
    qr = cv2.resize(qr, (size, size), interpolation=cv2.INTER_NEAREST)
    pad = size // 8
    card = np.full((size + 2 * pad + size // 4, size + 2 * pad, 3), 246, np.uint8)
    card[pad:pad + size, pad:pad + size] = cv2.cvtColor(qr, cv2.COLOR_GRAY2BGR)
    cv2.putText(card, code, (pad, pad + size + size // 6), cv2.FONT_HERSHEY_SIMPLEX, size / 220, (18, 24, 28), 2,
                cv2.LINE_AA)
    return card


def make(token: str, code: str, reading: str, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    st = render.random_style(rng)
    st.kind, st.positions, st.decimals, st.slant_deg, st.unit_label = "lcd", 6, len(reading.split(".")[1]), 4.0, True
    scale, _, _ = render.render_photo(rng, text=reading, style=st)

    W, H = 1200, 1600                                  # portrait phone photo, 3:4
    bg = np.zeros((H, W, 3), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    bg[:] = (150, 178, 205)                            # warm wooden counter (BGR)
    bg += (np.sin(xx / 23 + np.sin(yy / 140) * 3) * 9)[..., None]
    bg *= (1 - 0.25 * ((yy / H - 0.5) ** 2 + (xx / W - 0.5) ** 2))[..., None]

    sw = int(W * 0.82)                                 # the scale fills the guide box area
    sh = int(scale.shape[0] * sw / scale.shape[1])
    scale = cv2.resize(scale, (sw, sh), interpolation=cv2.INTER_AREA)
    y0 = int(H * 0.42 - sh / 2)
    x0 = (W - sw) // 2
    bg[y0:y0 + sh, x0:x0 + sw] = scale

    card = qr_card(token, code, 300)
    ch, cw = card.shape[:2]
    cy, cx = min(H - ch - 40, y0 + sh + 60), W - cw - 90
    bg[cy + 10:cy + ch + 10, cx + 10:cx + cw + 10] *= 0.6            # shadow
    bg[cy:cy + ch, cx:cx + cw] = card
    return np.clip(bg, 0, 255).astype(np.uint8)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--code")
    ap.add_argument("--new-draft", action="store_true", help="create a fresh draft order first")
    ap.add_argument("--reading", default="19.907")
    ap.add_argument("--token", help="QR token; looked up from the order when omitted")
    args = ap.parse_args()
    token = args.token
    if args.new_draft:
        with SessionLocal() as s:
            order = Order(id=uuid.uuid4(), code=_next_code(s), shop_id=SHOP_ID, karigar_id=KARIGAR_ID,
                          process="filigree", design="E2E camera test", pieces=1, status="draft",
                          qr_token=secrets.token_urlsafe(12), synthetic=True)
            s.add(order)
            s.commit()
            args.code, token = order.code, order.qr_token
    if args.code is None:
        raise SystemExit("give --code or --new-draft")
    if token is None:
        with SessionLocal() as s:
            order = s.scalar(select(Order).where(Order.code == args.code))
            if order is None:
                raise SystemExit(f"order {args.code} not found")
            token = order.qr_token
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{args.code}.jpg")
    cv2.imwrite(path, make(token, args.code, args.reading), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"{args.code} {path}" if args.new_draft else path)


if __name__ == "__main__":
    main()
