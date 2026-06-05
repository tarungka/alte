# src/alte_server/routes/sources.py
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from alte_server.auth import require_token
from alte_server.db import get_sessionmaker
from alte_server.models import Chunk, Source
from alte_server.schemas import SourceOut

router = APIRouter(dependencies=[Depends(require_token)])


@router.get("/sources", response_model=list[SourceOut])
def list_sources() -> list[SourceOut]:
    SessionLocal = get_sessionmaker()
    with SessionLocal() as db:
        counts = dict(
            db.execute(
                select(Chunk.source_id, func.count(Chunk.id)).group_by(Chunk.source_id)
            ).all()
        )
        sources = db.execute(select(Source).order_by(Source.created_at.desc())).scalars().all()
        return [
            SourceOut(
                id=s.id, type=s.type, title=s.title, status=s.status,
                original_filename=s.original_filename, origin=s.origin,
                chunk_count=counts.get(s.id, 0), error_message=s.error_message,
                created_at=s.created_at.isoformat(),
            )
            for s in sources
        ]
