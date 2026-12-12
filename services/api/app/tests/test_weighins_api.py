"""Scale-reading API, including the manual path (M3 acceptance: 'manual path works')."""
import cv2
import numpy as np
import pytest

from app.config import settings
from app.ml import scale_reader as sr
from ml.scale_ocr import render


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))


def _photo(text="19.907", seed=11):
    rng = np.random.default_rng(seed)
    st = render.random_style(np.random.default_rng(3))
    st.kind, st.positions, st.decimals, st.slant_deg, st.ghost = "lcd", 6, 3, 0.0, 0.0
    img, (x, y, w, h), _ = render.render_photo(rng, text=text, style=st)
    jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
    return jpg, {"box_x": x, "box_y": y, "box_w": w, "box_h": h}


def _read(api, jpg, form):
    return api.post("/api/weighins/read", files={"photo": ("scale.jpg", jpg, "image/jpeg")}, data=form)


def test_agreement_is_auto_accepted(api, monkeypatch):
    monkeypatch.setattr(sr, "read_b_all", lambda gray: [("19.907", 0.97)])
    jpg, form = _photo()
    r = _read(api, jpg, form)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["agreed"] is True and body["reading_g"] == "19.907" and body["needs_manual"] is False
    assert api.get(body["crop_url"]).status_code == 200

    c = api.post(f"/api/weighins/photos/{body['photo_id']}/confirm", json={"reading_g": "19.907"})
    assert c.json() == {"photo_id": body["photo_id"], "final_reading_mg": 19907, "agreed": True,
                        "manual_override": False, "flags": []}


def test_disagreement_goes_to_manual_path(api, monkeypatch):
    monkeypatch.setattr(sr, "read_b_all", lambda gray: [("19.901", 0.6)])
    jpg, form = _photo()
    body = _read(api, jpg, form).json()
    assert body["agreed"] is False and body["reading_g"] is None and body["needs_manual"] is True
    assert body["reader_a"] == "19.907" and body["reader_b"] == "19.901"

    c = api.post(f"/api/weighins/photos/{body['photo_id']}/confirm", json={"reading_g": "19.907"}).json()
    assert c["final_reading_mg"] == 19907 and c["manual_override"] is True
    assert c["flags"] == ["readers_disagree", "manual_entry"]


def test_typing_over_an_agreed_reading_is_flagged(api, monkeypatch):
    monkeypatch.setattr(sr, "read_b_all", lambda gray: [("19.907", 0.97)])
    jpg, form = _photo()
    pid = _read(api, jpg, form).json()["photo_id"]
    c = api.post(f"/api/weighins/photos/{pid}/confirm", json={"reading_g": "18.907"}).json()
    assert c["manual_override"] is True and c["final_reading_mg"] == 18907 and "manual_entry" in c["flags"]


def test_both_real_readers_on_a_clean_photo(api):
    """End to end with the real PaddleOCR model (no stubs)."""
    jpg, form = _photo()
    body = _read(api, jpg, form).json()
    assert body["reader_a"] == "19.907"
    assert body["reader_b"] is not None


def test_bad_inputs(api):
    assert _read(api, b"not an image", {}).status_code == 422
    jpg, form = _photo()
    assert _read(api, jpg, {"box_x": 1}).status_code == 422                 # partial box
    assert _read(api, jpg, {"box_x": 9000, "box_y": 9000, "box_w": 10, "box_h": 10}).status_code == 422


def test_confirm_validation(api):
    import uuid
    assert api.post(f"/api/weighins/photos/{uuid.uuid4()}/confirm",
                    json={"reading_g": "19.907"}).status_code == 404
    assert api.post(f"/api/weighins/photos/{uuid.uuid4()}/confirm",
                    json={"reading_g": "19.9"}).status_code == 422
