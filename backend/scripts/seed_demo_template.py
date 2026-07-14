"""Idempotent Backend-B competition template fixture."""

import json

from sqlalchemy import create_engine, text

from app.core.config import get_settings
from app.integrations.defaults import DEMO_ADMIN_ID, DEMO_INSTITUTION_ID


DEMO_TEMPLATE_ID = "66666666-6666-4666-8666-666666666666"


def main() -> None:
    schema = json.dumps({"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object", "properties": {"competitionName": {"type": "string", "minLength": 1, "maxLength": 100}, "awardLevel": {"type": "string", "minLength": 1, "maxLength": 50}, "role": {"type": "string", "maxLength": 50}, "issuedAt": {"type": "string", "format": "date"}}, "required": ["competitionName", "awardLevel", "issuedAt"], "additionalProperties": False}, ensure_ascii=False, separators=(",", ":"))
    disclosure = json.dumps({"showAwardLevel": True}, separators=(",", ":"))
    engine = create_engine(get_settings().migration_url(), pool_pre_ping=True)
    with engine.begin() as connection:
        connection.execute(text("""
            IF NOT EXISTS (SELECT 1 FROM credential_templates WHERE id=:id)
            INSERT INTO credential_templates(id,institution_id,category_id,code,name,version,schema_json,disclosure_policy_json,status,effective_at,created_by)
            SELECT :id,:institution_id,c.id,N'COMPETITION_BASIC',N'竞赛获奖基础模板',N'1.0',:schema_json,:disclosure_json,'ACTIVE',SYSUTCDATETIME(),:created_by
            FROM credential_categories c WHERE c.code='COMPETITION' AND c.institution_id IS NULL
        """), {"id": DEMO_TEMPLATE_ID, "institution_id": str(DEMO_INSTITUTION_ID), "schema_json": schema, "disclosure_json": disclosure, "created_by": str(DEMO_ADMIN_ID)})
    print(f"demo template ready: {DEMO_TEMPLATE_ID}")


if __name__ == "__main__":
    main()
