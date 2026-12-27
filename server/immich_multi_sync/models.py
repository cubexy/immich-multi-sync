from datetime import datetime, timedelta

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from immich_multi_sync.db import Base, UtcDateTime, now


class Admin(Base):
    __tablename__ = "admin"

    id: Mapped[int] = mapped_column(primary_key=True)
    password_hash: Mapped[str]
    totp_secret: Mapped[str]
    totp_last_step: Mapped[int] = mapped_column(default=0)


class LoginSession(Base):
    __tablename__ = "login_session"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)


class Server(Base):
    __tablename__ = "server"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    url: Mapped[str]
    api_key: Mapped[str]
    user_id: Mapped[str]
    user_name: Mapped[str]
    user_email: Mapped[str]
    version: Mapped[str]
    error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)


class Sync(Base):
    __tablename__ = "sync"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    interval_minutes: Mapped[int]
    mirror_removals: Mapped[bool] = mapped_column(default=False)
    mirror_until: Mapped[datetime | None] = mapped_column(UtcDateTime)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    last_checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    next_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    members: Mapped[list["Member"]] = relationship(
        order_by="Member.id", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def mirrors_now(self) -> bool:
        return self.mirror_removals and (self.mirror_until is None or self.mirror_until > now())

    def next_run(self, after: datetime) -> datetime:
        next_run = after + timedelta(minutes=self.interval_minutes)
        if self.mirrors_now and self.mirror_until:
            # Last removals
            last = self.mirror_until - timedelta(minutes=1)
            return min(next_run, last) if last > now() else next_run
        return next_run


class Member(Base):
    __tablename__ = "member"
    __table_args__ = (UniqueConstraint("sync_id", "server_id", "album_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sync_id: Mapped[int] = mapped_column(ForeignKey("sync.id", ondelete="CASCADE"))
    server_id: Mapped[int] = mapped_column(ForeignKey("server.id", ondelete="RESTRICT"))
    album_id: Mapped[str]
    album_name: Mapped[str]
    cover_asset_id: Mapped[str | None]
    asset_count: Mapped[int] = mapped_column(default=0)
    mode: Mapped[str]
    error: Mapped[str | None]

    server: Mapped[Server] = relationship()


class Copy(Base):
    """One asset of a member album, as last seen by the engine."""

    __tablename__ = "copy"
    __table_args__ = (UniqueConstraint("member_id", "asset_id"), Index("ix_copy_checksum", "member_id", "checksum"))

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    asset_id: Mapped[str]
    checksum: Mapped[str]
    in_album: Mapped[bool] = mapped_column(default=True)
    removal_due: Mapped[bool] = mapped_column(default=False)


class Run(Base):
    __tablename__ = "run"

    id: Mapped[int] = mapped_column(primary_key=True)
    sync_id: Mapped[int] = mapped_column(ForeignKey("sync.id", ondelete="CASCADE"), index=True)
    status: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    added: Mapped[int] = mapped_column(default=0)
    removed: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]

    issues: Mapped[list["Issue"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class Issue(Base):
    __tablename__ = "issue"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id", ondelete="CASCADE"), index=True)
    server_name: Mapped[str]
    filename: Mapped[str]
    message: Mapped[str]
