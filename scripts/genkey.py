"""Make an Ed25519 signing seed for the Work Passport (build.md 5.9) and write it into .env.

    python scripts/genkey.py          # sets PASSPORT_SIGNING_KEY_B64 in .env if it is empty; never prints the key
Rotating the key makes every passport shared so far show "signature invalid", so keep it once the demo is set up.
"""
import base64
import os
import re
from pathlib import Path

env = Path(__file__).resolve().parent.parent / ".env"
text = env.read_text(encoding="utf-8") if env.exists() else ""
if re.search(r"^PASSPORT_SIGNING_KEY_B64=\S+", text, re.M):
    print("PASSPORT_SIGNING_KEY_B64 is already set; left as it is")
else:
    seed = base64.b64encode(os.urandom(32)).decode()
    if re.search(r"^PASSPORT_SIGNING_KEY_B64=\s*$", text, re.M):
        text = re.sub(r"^PASSPORT_SIGNING_KEY_B64=\s*$", f"PASSPORT_SIGNING_KEY_B64={seed}", text, flags=re.M)
    else:
        text += ("" if text.endswith("\n") or not text else "\n") + f"PASSPORT_SIGNING_KEY_B64={seed}\n"
    env.write_text(text, encoding="utf-8")
    print("PASSPORT_SIGNING_KEY_B64 written to .env")
