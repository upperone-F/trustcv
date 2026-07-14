from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.service_dependency import get_backend_b_service
from app.core.config import Settings
from app.db.base import Base
from app.integrations.defaults import (
    DEMO_ADMIN_ID,
    DEMO_INSTITUTION_ID,
    DemoStudentDirectory,
    LocalObjectStorage,
    NullMerklePlacementReader,
    NullVerificationCacheInvalidator,
    StructuredLogAuditWriter,
)
from app.main import app
from app.models.backend_b import CredentialCategory, CredentialTemplate
from app.services.backend_b import BackendBService


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        category = CredentialCategory(
            institution_id=None,
            code="COMPETITION",
            name="竞赛获奖",
            sort_order=2,
            status="ACTIVE",
        )
        session.add(category)
        session.flush()
        template = CredentialTemplate(
            institution_id=DEMO_INSTITUTION_ID,
            category_id=category.id,
            code="COMPETITION_BASIC",
            name="竞赛获奖基础模板",
            version="1.0",
            schema_json={
                "type": "object",
                "properties": {
                    "competitionName": {"type": "string", "minLength": 1},
                    "awardLevel": {"type": "string", "minLength": 1},
                    "issuedAt": {"type": "string", "format": "date"},
                },
                "required": ["competitionName", "awardLevel", "issuedAt"],
                "additionalProperties": False,
            },
            disclosure_policy_json=None,
            status="ACTIVE",
            created_by=DEMO_ADMIN_ID,
        )
        session.add(template)
        session.commit()
    yield factory
    engine.dispose()


@pytest.fixture
def client(session_factory: sessionmaker[Session], tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite://",
        allow_dev_auth=True,
        app_secret="pytest-secret-with-stable-nonce-key",
        local_storage_path=tmp_path,
    )

    def service_override() -> Iterator[BackendBService]:
        with session_factory() as session:
            yield BackendBService(
                session,
                settings=settings,
                students=DemoStudentDirectory(),
                audit=StructuredLogAuditWriter(),
                storage=LocalObjectStorage(tmp_path),
                merkle=NullMerklePlacementReader(),
                cache=NullVerificationCacheInvalidator(),
            )

    app.dependency_overrides[get_backend_b_service] = service_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def template_id(session_factory: sessionmaker[Session]):
    with session_factory() as session:
        return session.scalar(select(CredentialTemplate.id))

