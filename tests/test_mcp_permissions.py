"""Check that the MCP database role cannot read sensitive employee columns."""

import os

import psycopg
import pytest


def test_mcp_role_cannot_read_salary() -> None:
    """The limited role must get a permission error for salary_inr."""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL is only set in the Docker app service")
    with psycopg.connect(database_url) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT salary_inr FROM employees LIMIT 1")
