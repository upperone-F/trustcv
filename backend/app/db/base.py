from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, FetchedValue, LargeBinary, Uuid, event
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, Mapped, Mapper, mapped_column

from app.core.time import utc_now


class Base(DeclarativeBase):
    pass


class UUIDPrimaryKeyMixin:
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class RowVersionMixin:
    # The Alembic migration creates this as SQL Server ROWVERSION. FetchedValue
    # keeps INSERT/UPDATE from writing it. SQLite tests receive a tiny app-side
    # emulation through the mapper hooks below.
    row_version: Mapped[bytes] = mapped_column(
        LargeBinary(8),
        nullable=False,
        server_default=FetchedValue(),
        server_onupdate=FetchedValue(),
    )


@event.listens_for(Mapper, "before_insert")
def _sqlite_rowversion_insert(
    mapper: Mapper, connection: Connection, target: object
) -> None:
    if connection.dialect.name == "sqlite" and hasattr(target, "row_version"):
        if getattr(target, "row_version", None) is None:
            setattr(target, "row_version", (1).to_bytes(8, "big"))


@event.listens_for(Mapper, "before_update")
def _sqlite_rowversion_update(
    mapper: Mapper, connection: Connection, target: object
) -> None:
    if connection.dialect.name == "sqlite" and hasattr(target, "row_version"):
        current = getattr(target, "row_version", None) or b"\x00" * 8
        setattr(target, "row_version", (int.from_bytes(current, "big") + 1).to_bytes(8, "big"))

