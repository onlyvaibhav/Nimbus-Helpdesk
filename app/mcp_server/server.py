"""Expose a small set of safe Postgres operations through MCP."""

import os
from datetime import date
from typing import Any

import psycopg
from mcp.server.fastmcp import FastMCP

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://mcp_user:mcp_readonly_pw@localhost:5432/helpdesk"
)
HOST = os.getenv("MCP_HOST", "0.0.0.0")
PORT = int(os.getenv("MCP_PORT", "8000"))
mcp = FastMCP("Nimbus Helpdesk", host=HOST, port=PORT,
              streamable_http_path="/mcp")


def connect() -> psycopg.Connection[Any]:
    """Open a connection using the restricted MCP database role."""
    return psycopg.connect(DATABASE_URL)


@mcp.tool()
def get_leave_balance(employee_id: str, leave_year: int | None = None) -> list[dict[str, Any]]:
    """Get leave totals, used days, and remaining days for one employee and year."""
    year = leave_year or date.today().year
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT leave_type, total_days, used_days, remaining_days
               FROM leave_balances WHERE employee_id = %s AND leave_year = %s
               ORDER BY leave_type""",
            (employee_id, year),
        )
        return [dict(zip(("leave_type", "total", "used", "remaining"), row))
                for row in cur.fetchall()]


@mcp.tool()
def get_profile(employee_id: str) -> dict[str, Any] | None:
    """Get the non-sensitive profile fields for one employee."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT full_name, department, role_title, manager_name, join_date
               FROM employees WHERE employee_id = %s""",
            (employee_id,),
        )
        row = cur.fetchone()
    return dict(zip(("name", "department", "role", "manager", "join_date"), row)) if row else None


@mcp.tool()
def list_tickets(employee_id: str) -> list[dict[str, Any]]:
    """List an employee's tickets without their descriptions."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT ticket_ref, title, priority, status FROM tickets
               WHERE employee_id = %s ORDER BY id""",
            (employee_id,),
        )
        return [dict(zip(("ref", "title", "priority", "status"), row))
                for row in cur.fetchall()]


@mcp.tool()
def create_ticket(employee_id: str, category: str, title: str,
                  description: str, priority: str) -> dict[str, str]:
    """Create a mock IT or HR ticket and return its reference."""
    category = category.upper()
    priority = priority.upper()
    if category not in {"IT", "HR"}:
        raise ValueError("category must be IT or HR")
    if priority not in {"P1", "P2", "P3"}:
        raise ValueError("priority must be P1, P2, or P3")
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO tickets (employee_id, category, title, description, priority)
               VALUES (%s, %s, %s, %s, %s) RETURNING ticket_ref""",
            (employee_id, category, title, description, priority),
        )
        row = cur.fetchone()
    return {"ticket_ref": row[0]}


def main() -> None:
    """Run this MCP server over streamable HTTP."""
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
