from sqlalchemy import bindparam, delete, select
from sqlalchemy.dialects.sqlite import insert

from immich_multi_sync.db import new_session
from immich_multi_sync.engine.planner import Seen
from immich_multi_sync.models import Copy

copies = Copy.__table__


def load(member_id: int) -> dict[str, Seen]:
    columns = select(copies.c.asset_id, copies.c.checksum, copies.c.in_album, copies.c.removal_due)
    with new_session() as db:
        rows = db.execute(columns.where(copies.c.member_id == member_id))
        return {asset_id: Seen(*seen) for asset_id, *seen in rows}


def save(member_id: int, rows: dict[str, Seen]) -> None:
    with new_session.begin() as db:
        _upsert(db, member_id, rows)


def replace(changes: dict[int, tuple[dict[str, Seen], dict[str, Seen]]]) -> None:
    """Writes the difference between the old and the new memory of each member at once."""
    with new_session.begin() as db:
        for member_id, (old, new) in changes.items():
            if gone := [{"member": member_id, "asset": asset_id} for asset_id in old.keys() - new.keys()]:
                where = copies.c.member_id == bindparam("member"), copies.c.asset_id == bindparam("asset")
                db.connection().execute(delete(copies).where(*where), gone)
            _upsert(db, member_id, dict(new.items() - old.items()))


def _upsert(db, member_id: int, rows: dict[str, Seen]) -> None:
    if rows:
        statement = insert(copies)
        new = {name: statement.excluded[name] for name in Seen._fields}
        statement = statement.on_conflict_do_update(index_elements=["member_id", "asset_id"], set_=new)
        values = [{"member_id": member_id, "asset_id": asset_id} | seen._asdict() for asset_id, seen in rows.items()]
        db.connection().execute(statement, values)


def forget(member_id: int, asset_id: str) -> None:
    replace({member_id: ({asset_id: Seen("")}, {})})
