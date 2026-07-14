from __future__ import annotations

import base64
import math
import re
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field


T = TypeVar("T")


def to_camel(value: str) -> str:
    return re.sub(r"_([a-z])", lambda match: match.group(1).upper(), value)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        extra="forbid",
    )


class Envelope(ApiModel, Generic[T]):
    code: str = "OK"
    message: str = "success"
    data: T
    trace_id: str
    timestamp: datetime


class PageData(ApiModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
    total_pages: int
    has_next: bool

    @classmethod
    def build(cls, *, items: list[T], page: int, page_size: int, total: int) -> "PageData[T]":
        total_pages = math.ceil(total / page_size) if total else 0
        return cls(
            items=items,
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
            has_next=page < total_pages,
        )


class Pagination(ApiModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


def encode_row_version(value: bytes) -> str:
    return base64.b64encode(value).decode("ascii")


def decode_row_version(value: str) -> bytes:
    candidate = value.strip().strip('"')
    decoded = base64.b64decode(candidate, validate=True)
    if len(decoded) != 8:
        raise ValueError("rowVersion must decode to exactly 8 bytes")
    return decoded

