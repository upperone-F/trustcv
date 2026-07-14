"""Print non-sensitive SQL Server column metadata for selected tables."""

from sqlalchemy import bindparam, create_engine, text

from app.core.config import get_settings


TABLES = (
    "institutions", "colleges", "users", "students",
    "credential_categories", "credential_templates", "credentials",
    "evidence_files", "review_records", "revocation_records", "correction_requests",
)


def main() -> None:
    engine = create_engine(get_settings().migration_url(), pool_pre_ping=True)
    statement = text(
        """
        SELECT t.name AS table_name, c.column_id, c.name AS column_name,
               ty.name AS type_name, c.max_length, c.is_nullable,
               dc.definition AS default_definition
        FROM sys.tables t
        JOIN sys.columns c ON c.object_id = t.object_id
        JOIN sys.types ty ON ty.user_type_id = c.user_type_id
        LEFT JOIN sys.default_constraints dc ON dc.object_id = c.default_object_id
        WHERE t.name IN :table_names
        ORDER BY t.name, c.column_id
        """
    ).bindparams(bindparam("table_names", expanding=True))
    with engine.connect() as connection:
        current = None
        for row in connection.execute(statement, {"table_names": TABLES}):
            if row.table_name != current:
                current = row.table_name
                print(f"[{current}]")
            print(
                f"{row.column_name} {row.type_name}({row.max_length}) "
                f"nullable={row.is_nullable} default={row.default_definition}"
            )


if __name__ == "__main__":
    main()
