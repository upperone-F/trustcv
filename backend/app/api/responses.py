from __future__ import annotations

from typing import Any

from fastapi import Request

from app.core.time import utc_now
from app.schemas.common import Envelope


def ok(request: Request, data: Any, message: str = "success") -> Envelope[Any]:
    return Envelope(
        data=data,
        message=message,
        trace_id=str(request.state.trace_id),
        timestamp=utc_now(),
    )

