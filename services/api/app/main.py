from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agents import runner
from app.routers import (challans, control_room, karigar_sim, ledger, orders, returns, shops, terms, tools, voice,
                         weighins)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    runner.start()            # event -> agent wiring and the follow-up clock (build.md 7.5)
    yield


app = FastAPI(title="SonaSetu API", version="0.9.0", lifespan=lifespan)
app.include_router(ledger.router)
app.include_router(control_room.router)
app.include_router(orders.router)
app.include_router(terms.router)
app.include_router(weighins.router)
app.include_router(shops.router)
app.include_router(challans.router)
app.include_router(voice.router)
app.include_router(tools.router)
app.include_router(karigar_sim.router)
app.include_router(returns.router)


@app.get("/api/health")
def health():
    return {"ok": True}
