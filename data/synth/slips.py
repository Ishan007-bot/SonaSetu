"""Refiner slips rendered from templates (plan.md 7: 60 slips; build.md 6.3; M10).

Three layouts modelled on common refinery paperwork: an assay certificate with a ruled table, a recovery receipt
with "label : value" lines, and a compact counter slip. Every value a Slip Reader must find is on the paper, among
the clutter real slips carry (address, GSTIN, method, terms, a rubber stamp). Then the photo is roughed up: a slight
turn and keystone, paper tint, uneven light, blur and sensor noise, so OCR sees something like a phone photo.

All names are invented. Labels (the exact values printed) go to data/synth/slips/labels.json.

    python -m data.synth.slips --n 60 --seed 7          # the eval set
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path("data/synth/slips")
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

REFINERS = [("Sri Lakshmi Refinery", "Sultanpet, Bengaluru 560053"),
            ("Kaveri Gold Refiners", "Avenue Road, Bengaluru 560002"),
            ("Bengal Assay & Refining Co.", "Bowbazar, Kolkata 700012"),
            ("Navaratna Melting Works", "Nagarthpet, Bengaluru 560002"),
            ("Shree Ambica Refinery", "Zaveri Bazaar, Mumbai 400003"),
            ("Mysore Bullion Assayers", "Chickpet, Bengaluru 560053")]
CUSTOMERS = ["Subrata Das", "Prosenjit Karmakar", "Tapas Mondal", "Manjunath Achar", "Biswajit Saha", "Ramesh Shetty",
             "Sujoy Pal", "Nagaraj Acharya", "Dipankar Ghosh", "Shivakumar Rao", "Goutam Dey", "Manas Sarkar"]
METHODS = ["Fire assay (cupellation)", "XRF + fire assay", "Fire assay"]


@dataclass
class Slip:
    file: str
    layout: str
    refiner_name: str
    lot_no: str
    date: str                 # ISO
    customer_name: str
    gross_weight_g: str       # as printed, 3 decimals
    fineness_ppt: str         # as printed
    fine_weight_g: str        # as printed, 3 decimals
    period_start: str
    period_end: str


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


def _dmy(d: date, style: int) -> str:
    return [d.strftime("%d-%m-%Y"), d.strftime("%d/%m/%Y"), d.strftime("%d %b %Y")][style]


def values(rng: np.random.Generator, *, customer: str | None = None, fine_mg: int | None = None,
           fineness: int | None = None, slip_date: date | None = None, period: tuple[date, date] | None = None,
           refiner: int | None = None, lot_no: str | None = None) -> dict:
    """The facts on one slip. fine = gross x fineness / 1000, as a refinery prints it (rounded to the mg)."""
    fineness = fineness or int(rng.integers(420, 780))
    if fine_mg is None:
        gross_mg = int(rng.integers(6_000, 60_000))
        fine_mg = round(gross_mg * fineness / 1000)
    else:
        gross_mg = round(fine_mg * 1000 / fineness)
        fine_mg = round(gross_mg * fineness / 1000)                     # what the refinery would print
    slip_date = slip_date or date(2026, 12, 4) - timedelta(days=int(rng.integers(0, 150)))
    # the period ends the day the sweepings are handed in, which is the slip date (build.md 6.3: date in period)
    period = period or (slip_date - timedelta(days=int(rng.integers(25, 40))), slip_date)
    ri = int(rng.integers(len(REFINERS))) if refiner is None else refiner
    return {"refiner_i": ri, "refiner_name": REFINERS[ri][0], "address": REFINERS[ri][1],
            "lot_no": lot_no or f"{['LOT', 'RL', 'SW'][ri % 3]}/{slip_date:%y%m}/{int(rng.integers(100, 9999)):04d}",
            "date": slip_date, "customer_name": customer or CUSTOMERS[int(rng.integers(len(CUSTOMERS)))],
            "gross_mg": gross_mg, "fineness": fineness, "fine_mg": fine_mg, "period": period,
            "method": METHODS[int(rng.integers(len(METHODS)))],
            "gstin": f"29AA{''.join(chr(65 + int(x)) for x in rng.integers(0, 26, 3))}{int(rng.integers(1000, 9999))}"
                     f"{chr(65 + int(rng.integers(26)))}1Z{int(rng.integers(1, 9))}",
            "date_style": int(rng.integers(3))}


def g(mg: int) -> str:
    return f"{mg / 1000:.3f}"


def _layout_certificate(v: dict) -> Image.Image:
    W, H = 1100, 1400
    im = Image.new("RGB", (W, H), (252, 250, 244))
    d = ImageDraw.Draw(im)
    hb, b, r, m = _font("DejaVuSerif-Bold.ttf", 46), _font("DejaVuSans-Bold.ttf", 30), _font("DejaVuSans.ttf", 28), _font("DejaVuSansMono.ttf", 30)
    d.text((W // 2, 80), v["refiner_name"].upper(), font=hb, fill=(40, 30, 20), anchor="mm")
    d.text((W // 2, 135), v["address"], font=r, fill=(70, 60, 50), anchor="mm")
    d.text((W // 2, 175), f"GSTIN {v['gstin']}  |  Ph 080-2226 4471", font=_font("DejaVuSans.ttf", 22), fill=(90, 80, 70), anchor="mm")
    d.line((60, 215, W - 60, 215), fill=(60, 50, 40), width=3)
    d.text((W // 2, 265), "ASSAY CERTIFICATE - SWEEPINGS LOT", font=b, fill=(30, 30, 30), anchor="mm")
    y = 330
    for k, val in [("Lot No.", v["lot_no"]), ("Date", _dmy(v["date"], v["date_style"])), ("Customer", v["customer_name"]),
                   ("Period", f"{_dmy(v['period'][0], 0)} to {_dmy(v['period'][1], 0)}")]:
        d.text((90, y), f"{k}", font=b, fill=(40, 40, 40)); d.text((360, y), f": {val}", font=r, fill=(20, 20, 20)); y += 60
    y += 30
    d.rectangle((80, y, W - 80, y + 290), outline=(60, 50, 40), width=3)
    cols = [(100, "Description"), (520, "Weight (g)"), (800, "Fineness")]
    for x, t in cols:
        d.text((x, y + 20), t, font=b, fill=(40, 40, 40))
    d.line((80, y + 75, W - 80, y + 75), fill=(60, 50, 40), width=2)
    d.text((100, y + 105), "Gross (melted)", font=r, fill=(20, 20, 20)); d.text((520, y + 105), g(v["gross_mg"]), font=m, fill=(10, 10, 10))
    d.text((800, y + 105), f"{v['fineness']}", font=m, fill=(10, 10, 10))
    d.text((100, y + 185), "Fine gold", font=b, fill=(20, 20, 20)); d.text((520, y + 185), g(v["fine_mg"]), font=_font("DejaVuSansMono-Bold.ttf", 32), fill=(10, 10, 10))
    d.text((800, y + 185), "999.9", font=m, fill=(10, 10, 10))
    y += 340
    d.text((90, y), f"Method: {v['method']}", font=r, fill=(50, 50, 50)); y += 50
    d.text((90, y), "Fine gold credited to customer metal account.", font=r, fill=(50, 50, 50)); y += 50
    d.text((90, y), "Subject to Bengaluru jurisdiction. E. & O.E.", font=_font("DejaVuSans.ttf", 22), fill=(90, 90, 90))
    d.text((W - 320, H - 150), "Assayer", font=b, fill=(40, 40, 40))
    return im


def _layout_receipt(v: dict) -> Image.Image:
    W, H = 1000, 1350
    im = Image.new("RGB", (W, H), (248, 246, 238))
    d = ImageDraw.Draw(im)
    hb, b, r = _font("DejaVuSans-Bold.ttf", 42), _font("DejaVuSans-Bold.ttf", 30), _font("DejaVuSans.ttf", 30)
    d.rectangle((0, 0, W, 170), fill=(120, 30, 30))
    d.text((50, 50), v["refiner_name"], font=hb, fill=(255, 240, 210))
    d.text((50, 110), v["address"], font=_font("DejaVuSans.ttf", 24), fill=(255, 230, 200))
    d.text((50, 215), "METAL RECOVERY RECEIPT", font=b, fill=(120, 30, 30))
    d.text((W - 50, 215), f"No. {v['lot_no']}", font=b, fill=(30, 30, 30), anchor="ra")
    lines = [("Date", _dmy(v["date"], v["date_style"])), ("Received from", v["customer_name"]),
             ("Work period", f"{_dmy(v['period'][0], 0)} - {_dmy(v['period'][1], 0)}"),
             ("Material", "Workshop sweepings (dust)"),
             ("Gross weight", f"{g(v['gross_mg'])} g"), ("Fineness", f"{v['fineness']} / 1000"),
             ("Fine gold recovered", f"{g(v['fine_mg'])} g"), ("Refining charges", "as per rate card")]
    y = 300
    for k, val in lines:
        d.text((50, y), f"{k}", font=r, fill=(70, 70, 70)); d.text((440, y), f": {val}", font=b if "gold" in k or "weight" in k else r, fill=(20, 20, 20))
        d.line((50, y + 52, W - 50, y + 52), fill=(210, 200, 185), width=1)
        y += 72
    d.text((50, y + 40), f"GSTIN: {v['gstin']}", font=_font("DejaVuSans.ttf", 24), fill=(90, 90, 90))
    d.text((50, y + 80), "Goods once refined cannot be returned in original form.", font=_font("DejaVuSans.ttf", 22), fill=(110, 110, 110))
    d.text((W - 60, H - 120), "Authorised signatory", font=_font("DejaVuSans.ttf", 26), fill=(60, 60, 60), anchor="ra")
    return im


def _layout_counter(v: dict) -> Image.Image:
    W, H = 900, 1150
    im = Image.new("RGB", (W, H), (255, 253, 247))
    d = ImageDraw.Draw(im)
    b, r, m = _font("DejaVuSansMono-Bold.ttf", 32), _font("DejaVuSansMono.ttf", 28), _font("DejaVuSansMono.ttf", 26)
    d.text((W // 2, 60), v["refiner_name"], font=_font("DejaVuSans-Bold.ttf", 36), fill=(20, 20, 20), anchor="mm")
    d.text((W // 2, 105), v["address"], font=m, fill=(60, 60, 60), anchor="mm")
    d.text((W // 2, 150), "-" * 46, font=m, fill=(80, 80, 80), anchor="mm")
    rows = [f"LOT   {v['lot_no']}", f"DATE  {_dmy(v['date'], v['date_style'])}", f"PARTY {v['customer_name']}",
            f"FROM  {_dmy(v['period'][0], 0)}", f"TO    {_dmy(v['period'][1], 0)}", "",
            f"GROSS WT     {g(v['gross_mg']):>10} g", f"FINENESS     {v['fineness']:>10}",
            f"FINE WT      {g(v['fine_mg']):>10} g", "", f"METHOD {v['method'][:24]}", f"GST {v['gstin']}"]
    y = 200
    for row in rows:
        d.text((70, y), row, font=b if row.startswith(("GROSS", "FINE ")) else r, fill=(15, 15, 15)); y += 56
    d.text((W // 2, y + 60), "*** THANK YOU ***", font=r, fill=(60, 60, 60), anchor="mm")
    return im


LAYOUTS = {"certificate": _layout_certificate, "receipt": _layout_receipt, "counter": _layout_counter}


def _stamp(im: Image.Image, rng: np.random.Generator, name: str) -> None:
    W, H = im.size
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy, R = int(W * rng.uniform(0.62, 0.8)), int(H * rng.uniform(0.8, 0.9)), int(rng.integers(85, 115))
    col = (40, 60, 150, 120) if rng.random() < 0.6 else (150, 40, 60, 120)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=col, width=6)
    d.ellipse((cx - R + 16, cy - R + 16, cx + R - 16, cy + R - 16), outline=col, width=3)
    d.text((cx, cy), name.split()[0].upper(), font=_font("DejaVuSans-Bold.ttf", 24), fill=col, anchor="mm")
    im.paste(layer.rotate(float(rng.uniform(-25, 25)), center=(cx, cy)), (0, 0), layer.rotate(float(rng.uniform(-25, 25)), center=(cx, cy)))


def photograph(im: Image.Image, rng: np.random.Generator, strength: float = 1.0) -> Image.Image:
    """A phone photo of the slip on a counter: keystone, a slight turn, tint, uneven light, blur, noise."""
    W, H = im.size
    pad = 90
    bg = Image.new("RGB", (W + 2 * pad, H + 2 * pad), tuple(int(x) for x in rng.integers(90, 150, 3)))
    bg.paste(im, (pad, pad))
    k = 0.035 * strength
    src = [(pad, pad), (W + pad, pad), (W + pad, H + pad), (pad, H + pad)]
    jit = lambda p: (p[0] + rng.uniform(-k, k) * W, p[1] + rng.uniform(-k, k) * H)  # noqa: E731
    dst = [jit(p) for p in src]
    coeffs = _perspective(dst, src)
    out = bg.transform(bg.size, Image.PERSPECTIVE, coeffs, Image.BICUBIC, fillcolor=(110, 100, 90))
    out = out.rotate(float(rng.uniform(-2.5, 2.5) * strength), resample=Image.BICUBIC, fillcolor=(110, 100, 90))
    a = np.asarray(out).astype(np.float32)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    light = 1 + 0.18 * strength * np.cos((xx / a.shape[1] - rng.uniform(0, 1)) * math.pi) * np.cos((yy / a.shape[0] - rng.uniform(0, 1)) * math.pi)
    tint = np.array([1.0, rng.uniform(0.95, 1.0), rng.uniform(0.86, 0.97)])
    a = a * light[..., None] * tint
    a += rng.normal(0, 4 + 5 * strength, a.shape)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    out = out.filter(ImageFilter.GaussianBlur(float(rng.uniform(0.3, 1.1) * strength)))
    return out.resize((int(out.width * 0.75), int(out.height * 0.75)), Image.LANCZOS)


def _perspective(pa, pb):
    A = []
    for (x, y), (X, Y) in zip(pa, pb):
        A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
    B = np.array([c for p in pb for c in p], dtype=float)
    return np.linalg.solve(np.array(A, dtype=float), B).tolist()


def render(v: dict, rng: np.random.Generator, layout: str | None = None, strength: float = 1.0) -> tuple[Image.Image, str]:
    layout = layout or list(LAYOUTS)[int(rng.integers(len(LAYOUTS)))]
    im = LAYOUTS[layout](v)
    _stamp(im, rng, v["refiner_name"])
    return photograph(im, rng, strength), layout


def label(v: dict, file: str, layout: str) -> Slip:
    return Slip(file=file, layout=layout, refiner_name=v["refiner_name"], lot_no=v["lot_no"], date=v["date"].isoformat(),
                customer_name=v["customer_name"], gross_weight_g=g(v["gross_mg"]), fineness_ppt=str(v["fineness"]),
                fine_weight_g=g(v["fine_mg"]), period_start=v["period"][0].isoformat(), period_end=v["period"][1].isoformat())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    labels = []
    for i in range(args.n):
        v = values(rng)
        im, layout = render(v, rng, list(LAYOUTS)[i % 3], strength=float(rng.uniform(0.6, 1.3)))
        name = f"slip_{i + 1:03d}.jpg"
        im.save(out / name, quality=int(rng.integers(72, 92)))
        labels.append(asdict(label(v, name, layout)))
    (out / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    print(f"{len(labels)} slips -> {out}")


if __name__ == "__main__":
    main()
