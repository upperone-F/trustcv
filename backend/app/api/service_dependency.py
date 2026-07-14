from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.integrations.container import (
    audit_writer,
    merkle_placement_reader,
    object_storage,
    student_directory,
    verification_cache_invalidator,
)
from app.services.backend_b import BackendBService


def get_backend_b_service(
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BackendBService:
    return BackendBService(
        session,
        settings=settings,
        students=student_directory(),
        audit=audit_writer(),
        storage=object_storage(),
        merkle=merkle_placement_reader(),
        cache=verification_cache_invalidator(),
    )

