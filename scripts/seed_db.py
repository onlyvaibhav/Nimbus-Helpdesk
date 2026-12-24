import os
import psycopg
from psycopg.rows import dict_row

# Database connection parameters from config
DB_USER = "helpdesk"
DB_PASSWORD = "helpdesk_pw"
DB_NAME = "helpdesk"

def main():
    conn = psycopg.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host="localhost"
    )
    conn.autocommit = True
    cur = conn.cursor()

    # Create tables (schema from 01_schema.sql)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS employees (
        employee_id TEXT PRIMARY KEY,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        phone TEXT NOT NULL,
        department TEXT NOT NULL,
        role_title TEXT NOT NULL,
        manager_name TEXT NOT NULL,
        join_date DATE NOT NULL,
        salary_inr INTEGER NOT NULL,
        pan_number TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS leave_balances (
        employee_id TEXT NOT NULL REFERENCES employees(employee_id),
        leave_year INTEGER NOT NULL,
        leave_type TEXT NOT NULL CHECK (leave_type IN ('casual', 'sick', 'earned')),
        total_days NUMERIC(4,1) NOT NULL,
        used_days NUMERIC(4,1) NOT NULL,
        remaining_days NUMERIC(4,1) GENERATED ALWAYS AS (total_days - used_days) STORED,
        PRIMARY KEY (employee_id, leave_year, leave_type)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        ticket_ref TEXT GENERATED ALWAYS AS ('TKT-' || lpad(id::text, 4, '0')) STORED,
        employee_id TEXT NOT NULL REFERENCES employees(employee_id),
        category TEXT NOT NULL CHECK (category IN ('IT', 'HR')),
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3')),
        status TEXT NOT NULL DEFAULT 'open',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)

    # Insert employees
    employees = [
        ('E101', 'Priya Sharma', 'priya.sharma@nimbus.example', '+91 98765 43101', 'Engineering', 'Senior Engineer', 'Vikram Rao', '2021-06-14', 1800000, 'ABCPS1101A'),
        ('E102', 'Rohan Mehta', 'rohan.mehta@nimbus.example', '+91 98765 43102', 'Engineering', 'Software Engineer', 'Priya Sharma', '2023-02-01', 1200000, 'ABCPM1102B'),
        ('E103', 'Ananya Iyer', 'ananya.iyer@nimbus.example', '+91 98765 43103', 'HR', 'HR Executive', 'Meera Nair', '2022-09-12', 900000, 'ABCPI1103C'),
        ('E104', 'Karan Verma', 'karan.verma@nimbus.example', '+91 98765 43104', 'Finance', 'Accountant', 'Sunil Gupta', '2020-01-20', 1000000, 'ABCPV1104D'),
        ('E105', 'Sneha Reddy', 'sneha.reddy@nimbus.example', '+91 98765 43105', 'IT', 'IT Support Engineer', 'Arjun Menon', '2024-04-08', 800000, 'ABCPR1105E')
    ]

    # Check if already seeded
    cur.execute("SELECT COUNT(*) FROM employees")
    if cur.fetchone()[0] > 0:
        print("Database already seeded, skipping")
        return

    # Insert employees
    employees = [
        ('E101', 'Priya Sharma', 'priya.sharma@nimbus.example', '+91 98765 43101', 'Engineering', 'Senior Engineer', 'Vikram Rao', '2021-06-14', 1800000, 'ABCPS1101A'),
        ('E102', 'Rohan Mehta', 'rohan.mehta@nimbus.example', '+91 98765 43102', 'Engineering', 'Software Engineer', 'Priya Sharma', '2023-02-01', 1200000, 'ABCPM1102B'),
        ('E103', 'Ananya Iyer', 'ananya.iyer@nimbus.example', '+91 98765 43103', 'HR', 'HR Executive', 'Meera Nair', '2022-09-12', 900000, 'ABCPI1103C'),
        ('E104', 'Karan Verma', 'karan.verma@nimbus.example', '+91 98765 43104', 'Finance', 'Accountant', 'Sunil Gupta', '2020-01-20', 1000000, 'ABCPV1104D'),
        ('E105', 'Sneha Reddy', 'sneha.reddy@nimbus.example', '+91 98765 43105', 'IT', 'IT Support Engineer', 'Arjun Menon', '2024-04-08', 800000, 'ABCPR1105E')
    ]

    for emp in employees:
        cur.execute("""
        INSERT INTO employees (employee_id, full_name, email, phone, department, role_title, manager_name, join_date, salary_inr, pan_number)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, emp)

    # Insert leave balances
    leave_balances = [
        ('E101', 2026, 'casual', 12, 3),
        ('E101', 2026, 'sick', 10, 1),
        ('E101', 2026, 'earned', 15, 6),
        ('E102', 2026, 'casual', 12, 5),
        ('E102', 2026, 'sick', 10, 2),
        ('E102', 2026, 'earned', 15, 4),
        ('E103', 2026, 'casual', 12, 8),
        ('E103', 2026, 'sick', 10, 0),
        ('E103', 2026, 'earned', 15, 10),
        ('E104', 2026, 'casual', 12, 12),
        ('E104', 2026, 'sick', 10, 4),
        ('E104', 2026, 'earned', 15, 2),
        ('E105', 2026, 'casual', 12, 2),
        ('E105', 2026, 'sick', 10, 5),
        ('E105', 2026, 'earned', 15, 0)
    ]

    for lb in leave_balances:
        cur.execute("""
        INSERT INTO leave_balances (employee_id, leave_year, leave_type, total_days, used_days)
        VALUES (%s, %s, %s, %s, %s)
        """, lb)

    # Insert one ticket
    tickets = [
        ('E104', 'IT', 'Cannot connect to VPN', 'VPN client shows "authentication failed" since Monday.', 'P3')
    ]

    for tk in tickets:
        cur.execute("""
        INSERT INTO tickets (employee_id, category, title, description, priority)
        VALUES (%s, %s, %s, %s, %s)
        """, tk)

    print("Database seeded successfully")
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()