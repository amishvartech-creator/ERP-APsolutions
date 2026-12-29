from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import Base, check_database_connection, engine
from app.main import app


def test_sqlalchemy_naming_conventions_configured():
    assert "fk" in Base.metadata.naming_convention
    assert "uq" in Base.metadata.naming_convention
    assert "ix" in Base.metadata.naming_convention


def test_cloud_mysql_url_normalizes_to_pymysql_driver():
    normalized = Settings.normalize_database_url("mysql://user:pass@cloud-mysql:3306/erp")
    assert normalized == "mysql+pymysql://user:pass@cloud-mysql:3306/erp"


def test_live_mysql_connection_and_readiness_endpoint():
    settings = get_settings()
    info = check_database_connection(engine)
    assert info["connected"] is True
    assert info["database"] == settings.DB_NAME

    with engine.connect() as conn:
        charset_row = conn.execute(
            text(
                "SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME "
                "FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = :db"
            ),
            {"db": settings.DB_NAME},
        ).mappings().one()
        assert charset_row["DEFAULT_CHARACTER_SET_NAME"] == "utf8mb4"
        assert charset_row["DEFAULT_COLLATION_NAME"] == "utf8mb4_unicode_ci"

    client = TestClient(app)
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    payload = res.json()
    assert payload["status"] == "ready"
    assert payload["database"]["connected"] is True
