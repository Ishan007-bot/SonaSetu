"""M12: Work Passport sign/verify, consent, share expiry (build.md 5.9, 13, 15)."""
import base64
import json

import pytest

from app.config import settings
from app.domain import passport as pp
from app.tests.test_wastage import _issued, _return


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setattr(settings, "PASSPORT_SIGNING_KEY_B64", base64.b64encode(bytes(range(32))).decode())


def _verify_like_the_browser(served: dict, pub_b64u: str) -> bool:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    try:
        Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(pad(pub_b64u))).verify(
            base64.urlsafe_b64decode(pad(served["signature"])), served["payload_text"].encode())
        return True
    except Exception:  # noqa: BLE001
        return False


def test_sign_and_verify_and_any_change_breaks_it():
    text = pp.canonical({"b": 1, "a": "ತಿಂಗಳು", "n": {"z": None, "y": "5.9"}})
    assert text == '{"a":"ತಿಂಗಳು","b":1,"n":{"y":"5.9","z":null}}'
    sig = pp.sign(text)
    assert pp.verify(text, sig)
    assert not pp.verify(text.replace('"b":1', '"b":8'), sig)
    assert not pp.verify(text, sig[:-2] + ("AA" if not sig.endswith("AA") else "BB"))


def test_nothing_is_shared_without_consent(api, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id)
    _return(api, code, 18600, 250)
    card = api.get(f"/api/passport/{karigar_id}").json()
    assert card["summary"]["orders_completed"] == 1 and card["consent"]["share_volume"] is False

    s = api.post(f"/api/passport/{karigar_id}/share", json={"audience": "lender", "days": 7}).json()
    payload = json.loads(s["payload_text"])
    assert payload["summary"] == {} and payload["consented"] == [] and payload["karigar"]["name"] == "Test Karigar"

    api.put(f"/api/passport/{karigar_id}/consent", json={"share_ontime": True, "share_volume": True})
    s = api.post(f"/api/passport/{karigar_id}/share", json={"audience": "lender", "days": 7}).json()
    payload = json.loads(s["payload_text"])
    assert set(payload["summary"]) == {"orders_completed", "months_active", "shops_worked_with", "on_time_pct",
                                       "orders_with_due_date"}                       # no wastage: not consented
    assert payload["token"] == s["token"] and s["verify_path"] == f"/verify/{s['token']}"


def test_verify_endpoint_serves_exactly_what_was_signed(api, shop_id, karigar_id):
    api.put(f"/api/passport/{karigar_id}/consent", json={"share_volume": True})
    token = api.post(f"/api/passport/{karigar_id}/share", json={"days": 1}).json()["token"]
    served = api.get(f"/api/verify/{token}").json()
    pub = api.get("/.well-known/sonasetu-passport-key").json()
    assert pub["alg"] == "Ed25519" and not served["expired"]
    assert _verify_like_the_browser(served, pub["public_key"])                   # "Signature valid"
    forged = {**served, "payload_text": served["payload_text"].replace('"orders_completed":0', '"orders_completed":7')}
    assert forged["payload_text"] != served["payload_text"]
    assert not _verify_like_the_browser(forged, pub["public_key"])               # changed payload -> invalid
    assert api.get("/api/verify/not-a-token").status_code == 404


def test_expired_share_is_marked(api, session, karigar_id):
    from datetime import datetime, timedelta, timezone

    from app.models import PassportShare
    token = api.post(f"/api/passport/{karigar_id}/share", json={"days": 1}).json()["token"]
    sh = session.get(PassportShare, token)
    sh.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    session.commit()
    assert api.get(f"/api/verify/{token}").json()["expired"] is True
