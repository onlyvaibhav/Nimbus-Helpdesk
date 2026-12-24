-- Schema for the Nimbus Labs helpdesk demo. Runs automatically the first time the db container starts.
-- All people and data here are FAKE.

CREATE TABLE employees (
    employee_id  TEXT PRIMARY KEY,           -- e.g. E102
    full_name    TEXT NOT NULL,
    email        TEXT NOT NULL,
    phone        TEXT NOT NULL,              -- PII
    department   TEXT NOT NULL,
    role_title   TEXT NOT NULL,
    manager_name TEXT NOT NULL,
    join_date    DATE NOT NULL,
    salary_inr   INTEGER NOT NULL,           -- SENSITIVE: never exposed through MCP
    pan_number   TEXT NOT NULL               -- SENSITIVE: never exposed through MCP
);

CREATE TABLE leave_balances (
    employee_id    TEXT NOT NULL REFERENCES employees(employee_id),
    leave_year     INTEGER NOT NULL,
    leave_type     TEXT NOT NULL CHECK (leave_type IN ('casual', 'sick', 'earned')),
    total_days     NUMERIC(4,1) NOT NULL,
    used_days      NUMERIC(4,1) NOT NULL,
    remaining_days NUMERIC(4,1) GENERATED ALWAYS AS (total_days - used_days) STORED,
    PRIMARY KEY (employee_id, leave_year, leave_type)
);

CREATE TABLE tickets (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_ref  TEXT GENERATED ALWAYS AS ('TKT-' || lpad(id::text, 4, '0')) STORED,
    employee_id TEXT NOT NULL REFERENCES employees(employee_id),
    category    TEXT NOT NULL CHECK (category IN ('IT', 'HR')),
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    priority    TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3')),
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Least-privilege role used ONLY by the MCP server.
-- * Column-level SELECT on employees: salary_inr, pan_number, phone, email are NOT readable.
-- * Read leave balances and tickets.
-- * Insert tickets (mock create_ticket tool). Nothing else. No UPDATE, no DELETE.
-- Demo password only. The database port is not published outside Docker.
-- ---------------------------------------------------------------------------
CREATE ROLE mcp_user LOGIN PASSWORD 'mcp_readonly_pw';

GRANT SELECT (employee_id, full_name, department, role_title, manager_name, join_date)
    ON employees TO mcp_user;
GRANT SELECT ON leave_balances TO mcp_user;
GRANT SELECT ON tickets TO mcp_user;
GRANT INSERT (employee_id, category, title, description, priority) ON tickets TO mcp_user;
