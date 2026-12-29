import re
from sqlalchemy import create_engine, text
from app.core.config import get_settings


_VALID_DB_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def ensure_database_exists(db_name: str | None = None) -> str:
    """Create the target MySQL/MariaDB schema with utf8mb4_unicode_ci if absent."""
    settings = get_settings()
    target_db = db_name or settings.DB_NAME
    if not _VALID_DB_NAME.match(target_db):
        raise ValueError(f"Invalid database name: {target_db}")

    password_part = f":{settings.DB_PASSWORD}" if settings.DB_PASSWORD else ""
    server_url = (
        f"mysql+pymysql://{settings.DB_USER}{password_part}"
        f"@{settings.DB_HOST}:{settings.DB_PORT}/?charset=utf8mb4"
    )
    server_engine = create_engine(server_url, future=True)
    try:
        with server_engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{target_db}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            )
    finally:
        server_engine.dispose()
    return target_db


if __name__ == "__main__":
    created = ensure_database_exists()
    print(f"Database ready: {created}")
