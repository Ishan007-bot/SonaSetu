#!/bin/sh
# build.md 14 steps 2-3 and 5 on a fresh VM (after `cp .env.example .env` and filling in the secrets).
set -eu
grep -q '^PASSPORT_SIGNING_KEY_B64=.' .env || python3 scripts/genkey.py
docker compose --profile full up -d --build
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -m data.synth.generate --seed 42
docker compose exec -T -w /srv api python -m ml.eval.eval_agent --smoke
echo "Up. Point DNS at this VM; set the Lyzr tool server URL to PUBLIC_BASE_URL/tools."
