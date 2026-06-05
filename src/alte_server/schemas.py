# src/alte_server/schemas.py
from pydantic import BaseModel


class IngestResponse(BaseModel):
    source_id: str
    status: str


class SourceOut(BaseModel):
    id: str
    type: str
    title: str | None
    status: str
    original_filename: str | None
    origin: str
    chunk_count: int
    error_message: str | None
    created_at: str
