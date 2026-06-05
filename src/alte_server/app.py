# src/alte_server/app.py
from fastapi import FastAPI

from alte_server.routes import ingest, sources

app = FastAPI(title="Alte")
app.include_router(ingest.router)
app.include_router(sources.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
