from fastapi import FastAPI

from app.routers import control_room, ledger

app = FastAPI(title="SonaSetu API", version="0.1.0")
app.include_router(ledger.router)
app.include_router(control_room.router)


@app.get("/api/health")
def health():
    return {"ok": True}
