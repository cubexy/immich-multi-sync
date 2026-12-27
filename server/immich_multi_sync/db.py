from datetime import UTC, datetime

from sqlalchemy import DateTime, Engine, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from immich_multi_sync import config


class Base(DeclarativeBase):
    pass


class UtcDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect):
        return value.replace(tzinfo=UTC) if value else None


new_session = sessionmaker(class_=Session, expire_on_commit=False)


def now() -> datetime:
    return datetime.now(UTC)


def init_db() -> Engine:
    from immich_multi_sync import models  # noqa: F401

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{config.DATA_DIR / 'immich-multi-sync.db'}")

    @event.listens_for(engine, "connect")
    def set_pragmas(connection, _):
        for pragma in ("journal_mode=WAL", "foreign_keys=ON", "busy_timeout=5000"):
            connection.execute(f"PRAGMA {pragma}")

    Base.metadata.create_all(engine)
    new_session.configure(bind=engine)
    return engine
