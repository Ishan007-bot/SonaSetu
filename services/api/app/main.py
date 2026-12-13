from fastapi import FastAPI

from app.routers import challans, control_room, ledger, orders, shops, terms, voice, weighins

app = FastAPI(title="SonaSetu API", version="0.6.0")
app.include_router(ledger.router)
app.include_router(control_room.router)
app.include_router(orders.router)
app.include_router(terms.router)
app.include_router(weighins.router)
app.include_router(shops.router)
app.include_router(challans.router)
app.include_router(voice.router)


@app.get("/api/health")
def health():
    return {"ok": True}
