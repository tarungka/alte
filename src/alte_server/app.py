# src/alte_server/app.py
from fastapi import FastAPI

from alte_server.routes import ingest

app = FastAPI(title="Alte")
app.include_router(ingest.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
