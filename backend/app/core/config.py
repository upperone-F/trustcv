from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
WORKSPACE_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(WORKSPACE_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_secret: str = "dev-only-change-me"
    api_title: str = "大学生可信简历系统 Backend-B"
    allow_dev_auth: bool = True

    database_url: str | None = None
    migration_database_url: str | None = None
    db_host: str = "localhost"
    db_port: int = 1433
    db_name: str = "TrustCV"
    db_user: str = "trustcv_app"
    db_password: str = ""
    db_driver: str = "ODBC Driver 18 for SQL Server"
    db_dialect: str = "auto"
    db_encrypt: str = "yes"
    db_trust_server_certificate: str = "yes"

    migration_db_host: str = "localhost"
    migration_db_port: int = 1433
    migration_db_name: str = "TrustCV"
    migration_db_user: str = "trustcv_migrator"
    migration_db_password: str = ""

    storage_backend: str = "local"
    local_storage_path: Path = Field(default=Path(".storage"))
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "trustcv-evidence"
    minio_secure: bool = False

    max_evidence_bytes: int = 20 * 1024 * 1024
    max_evidence_files: int = 10

    @model_validator(mode="after")
    def validate_production(self) -> "Settings":
        if self.app_env.lower() == "production":
            if self.allow_dev_auth:
                raise ValueError("ALLOW_DEV_AUTH must be false in production")
            if self.app_secret == "dev-only-change-me":
                raise ValueError("APP_SECRET must be changed in production")
            if self.storage_backend.lower() != "minio":
                raise ValueError("STORAGE_BACKEND must be minio in production")
            if not all((self.minio_access_key, self.minio_secret_key, self.minio_bucket)):
                raise ValueError("MinIO credentials and bucket are required in production")
        return self

    def _pymssql_url(self, *, migration: bool = False) -> str:
        user = self.migration_db_user if migration else self.db_user
        password = self.migration_db_password if migration else self.db_password
        host = self.migration_db_host if migration else self.db_host
        port = self.migration_db_port if migration else self.db_port
        name = self.migration_db_name if migration else self.db_name
        return (
            f"mssql+pymssql://{quote_plus(user)}:{quote_plus(password)}@"
            f"{host}:{port}/{name}"
        )

    def runtime_url(self) -> str:
        if self.database_url:
            return self.database_url
        if self.db_dialect.lower() in {"auto", "pymssql"}:
            use_pymssql = self.db_dialect.lower() == "pymssql"
            if not use_pymssql:
                try:
                    import pyodbc

                    use_pymssql = self.db_driver not in pyodbc.drivers()
                except ImportError:
                    use_pymssql = True
            if use_pymssql:
                return self._pymssql_url()
        query = quote_plus(
            f"DRIVER={{{self.db_driver}}};"
            f"SERVER={self.db_host},{self.db_port};"
            f"DATABASE={self.db_name};UID={self.db_user};PWD={self.db_password};"
            f"Encrypt={self.db_encrypt};"
            f"TrustServerCertificate={self.db_trust_server_certificate}"
        )
        return f"mssql+pyodbc:///?odbc_connect={query}"

    def migration_url(self) -> str:
        return self.migration_database_url or self._pymssql_url(migration=True)

    def resolved_local_storage_path(self) -> Path:
        path = self.local_storage_path
        return path if path.is_absolute() else BACKEND_DIR / path


@lru_cache
def get_settings() -> Settings:
    return Settings()

