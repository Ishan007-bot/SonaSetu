import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agents import runner
from app.routers import whatsapp as whatsapp_router
from app.routers import (challans, control_room, karigar_sim, ledger, orders, passport, refiner, returns, settlements, shops, terms, tools,
                         voice,
                         weighins)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.channels import whatsapp as wa_channel
    wa_channel.start()        # real WhatsApp, only when WHATSAPP_ENABLED and the keys are set
    runner.start()            # event -> agent wiring and the follow-up clock (build.md 7.5)
    if os.environ.get("SLIP_OCR_WARMUP", "1") == "1":   # the refiner's first slip should not wait for model loading
        from app.ml import slip_ocr
        samples = [str(refiner.SAMPLES / s["file"]) for s in refiner._samples()]
        threading.Thread(target=slip_ocr.warm_up, args=(samples,), name="slip-ocr-warmup", daemon=True).start()
    yield


app = FastAPI(title="SonaSetu API", version="0.12.0", lifespan=lifespan)
app.include_router(ledger.router)
app.include_router(settlements.router)
app.include_router(passport.router)
app.include_router(control_room.router)
app.include_router(orders.router)
app.include_router(terms.router)
app.include_router(weighins.router)
app.include_router(shops.router)
app.include_router(challans.router)
app.include_router(voice.router)
app.include_router(tools.router)
app.include_router(karigar_sim.router)
app.include_router(whatsapp_router.router)
app.include_router(returns.router)
app.include_router(refiner.router)


@app.get("/api/health")
def health():
    return {"ok": True}
