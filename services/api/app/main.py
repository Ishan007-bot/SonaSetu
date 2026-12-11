from fastapi import FastAPI

from app.routers import control_room, ledger, orders, terms

app = FastAPI(title="SonaSetu API", version="0.2.0")
app.include_router(ledger.router)
app.include_router(control_room.router)
app.include_router(orders.router)
app.include_router(terms.router)


@app.get("/api/health")
def health():
    return {"ok": True}
