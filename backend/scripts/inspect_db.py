"""Read-only schema/connection diagnostic; never prints credentials."""

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def main() -> None:
    engine = create_engine(get_settings().migration_url(), pool_pre_ping=True)
    with engine.connect() as connection:
        database_name, table_count = connection.execute(
            text("SELECT DB_NAME(), COUNT_BIG(1) FROM sys.tables")
        ).one()
        category_count = connection.execute(
            text("SELECT COUNT_BIG(1) FROM credential_categories")
        ).scalar_one()
        print(f"database={database_name} tables={table_count} categories={category_count}")


if __name__ == "__main__":
    main()
