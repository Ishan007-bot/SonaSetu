import numpy as np
import pytest

from app.ml import scale_reader as sr
from ml.scale_ocr import render


@pytest.mark.parametrize("raw,clean", [
    ("19.907", "19.907"), (" 19.907 g", "19.907"), ("19.9O7", "19.907"), ("l9.907", "19.907"),
    ("19,907", "19.907"), ("0.62 gm", "0.62"), ("125.40g", "125.40"), (None, ""), ("", ""),
])
def test_normalise(raw, clean):
    assert sr.normalise(raw) == clean


@pytest.mark.parametrize("s,ok", [("19.907", True), ("0.62", True), ("1234.50", True),
                                  ("19.9", False), ("12345.00", False), ("19907", False), (".907", False)])
def test_weight_shape(s, ok):
    assert bool(sr.WEIGHT_RE.match(s)) is ok


def test_to_mg_is_exact():
    assert sr.to_mg("19.907") == 19907
    assert sr.to_mg("0.62") == 620
    assert sr.to_mg("125.40") == 125400


def _hero_style(kind="lcd"):
    rng = np.random.default_rng(3)
    st = render.random_style(rng)
    st.kind, st.positions, st.decimals, st.slant_deg, st.unit_label = kind, 6, 3, 6.0, True
    if kind == "led":
        st.bg, st.fg = (20, 20, 20), (40, 50, 255)
    return st


@pytest.mark.parametrize("kind", ["lcd", "led"])
def test_reader_a_reads_hero_weight(kind):
    rng = np.random.default_rng(11)
    img, box, text = render.render_photo(rng, text="19.907", style=_hero_style(kind))
    a, conf = sr.read_a(sr.preprocess(img, box))
    assert a == "19.907" and conf > 0.5


def test_reader_a_on_seeded_renders():
    rng = np.random.default_rng(123)
    n, ok = 40, 0
    for _ in range(n):
        img, box, text = render.render_photo(rng)
        ok += sr.normalise(sr.read_a(sr.preprocess(img, box))[0]) == text   # as read() does
    # regression floor for reader A alone (measured 32/40 on this seed, 89% on the 100-photo eval
    # set). Safety does not rest on A alone: a reading is accepted only when B agrees.
    assert ok / n >= 0.75


def test_bad_box_is_rejected():
    img = np.zeros((100, 100, 3), np.uint8)
    with pytest.raises(ValueError):
        sr.preprocess(img, (500, 500, 50, 50))


def test_decode_rejects_non_images():
    with pytest.raises(ValueError):
        sr.decode_image(b"not an image")


def test_reader_a_works_from_any_thread():
    """The API serves requests on worker threads; reading must work on each of them."""
    from concurrent.futures import ThreadPoolExecutor
    rng = np.random.default_rng(11)
    img, box, _ = render.render_photo(rng, text="19.907", style=_hero_style("lcd"))
    gray = sr.preprocess(img, box)
    sr.read_a(gray)                                   # load the model on this thread first
    for _ in range(2):
        with ThreadPoolExecutor(1) as ex:             # a fresh thread each time
            assert ex.submit(sr.read_a, gray).result()[0] == "19.907"
