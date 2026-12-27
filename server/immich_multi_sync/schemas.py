from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from immich_multi_sync.db import now

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=256)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


def in_future(date: datetime) -> datetime:
    if date <= now():
        raise ValueError
    return date


EndDate = Annotated[AwareDatetime, AfterValidator(in_future)]
Mode = Literal["both", "send", "receive"]
RunStatus = Literal["running", "success", "partial", "failed", "cancelled"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Auth
class AuthState(BaseModel):
    setup_required: bool
    authenticated: bool
    version: str


class TotpStartIn(BaseModel):
    password: Password


class TotpStartOut(BaseModel):
    secret: str
    qr_svg: str


class TotpConfirmIn(BaseModel):
    password: Password
    code: Code


class CodeIn(BaseModel):
    code: Code


class LoginIn(BaseModel):
    password: Annotated[str, StringConstraints(max_length=256)]
    code: Code


class PasswordChangeIn(LoginIn):
    new_password: Password


# Servers
class ServerCheckIn(BaseModel):
    url: str
    api_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ServerCheckOut(BaseModel):
    url: str
    version: str
    user_name: str
    user_email: str
    missing_permissions: list[str]


class ServerIn(ServerCheckIn):
    name: Name


class ServerPatch(BaseModel):
    name: Name | None = None
    url: str | None = None
    api_key: str | None = None


class ServerOut(Out):
    id: int
    name: str
    url: str
    user_name: str
    user_email: str
    version: str
    error: str | None
    sync_count: int


class AlbumOut(BaseModel):
    id: str
    name: str
    owner_name: str
    asset_count: int
    cover_asset_id: str | None
    can_edit: bool


# Syncs
class MemberIn(BaseModel):
    server_id: int
    album_id: str
    mode: Mode = "both"


class SyncIn(BaseModel):
    name: Name
    interval_minutes: Annotated[int, Field(ge=1, le=10080)] = 15
    mirror_removals: bool = False
    mirror_until: EndDate | None = None
    members: Annotated[list[MemberIn], Field(min_length=2, max_length=20)]


class SyncPatch(BaseModel):
    name: Name | None = None
    enabled: bool | None = None
    interval_minutes: Annotated[int, Field(ge=1, le=10080)] | None = None
    mirror_removals: bool | None = None
    mirror_until: EndDate | None = None
    members: Annotated[list[MemberIn], Field(min_length=2, max_length=20)] | None = None


class MemberOut(Out):
    id: int
    server_id: int
    server_name: str
    album_id: str
    album_name: str
    album_url: str
    cover_asset_id: str | None
    asset_count: int
    mode: Mode
    error: str | None


class Progress(BaseModel):
    phase: Literal["comparing", "copying", "removing"]
    done: int = 0
    total: int = 0
    bytes_done: int = 0
    current: str | None = None


class RunOut(Out):
    id: int
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    added: int
    removed: int
    failed: int
    error: str | None


class IssueOut(Out):
    server_name: str
    filename: str
    message: str


class RunDetail(RunOut):
    issues: list[IssueOut]


class SyncOut(Out):
    id: int
    name: str
    enabled: bool
    interval_minutes: int
    mirror_removals: bool
    mirror_until: datetime | None
    last_checked_at: datetime | None
    next_run_at: datetime | None
    members: list[MemberOut]
    last_run: RunOut | None
    progress: Progress | None


class PreviewIn(BaseModel):
    members: Annotated[list[MemberIn], Field(min_length=2, max_length=20)]


class PreviewMember(BaseModel):
    server_id: int
    album_id: str
    asset_count: int
    will_receive: int


class PreviewOut(BaseModel):
    members: list[PreviewMember]
