from fastapi import HTTPException
from sqlalchemy.orm import Session

from immich_multi_sync.models import Run, Server, Sync

MISSING = {
    Server: "This server does not exist anymore",
    Sync: "This sync does not exist anymore",
    Run: "This run does not exist anymore",
}


def get_or_404[T](db: Session, model: type[T], id: int) -> T:
    row = db.get(model, id)
    if row is None:
        raise HTTPException(404, MISSING[model])
    return row
