"""Hosted databases hand out postgres:// URLs; the app must turn them into a driver SQLAlchemy can use."""
from app.core.config import normalise_db_url


def test_postgres_urls_from_hosts_use_the_psycopg_driver():
    assert normalise_db_url("postgres://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalise_db_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalise_db_url("  postgres://u@h/db  ") == "postgresql+psycopg://u@h/db"


def test_other_urls_are_left_alone():
    assert normalise_db_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"
    assert normalise_db_url("sqlite:///./data/hirecheck.db") == "sqlite:///./data/hirecheck.db"
    assert normalise_db_url("") == ""
