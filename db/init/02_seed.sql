-- Fake demo data. Leave year = 2026. Totals: casual 12, sick 10, earned 15.

INSERT INTO employees (employee_id, full_name, email, phone, department, role_title, manager_name, join_date, salary_inr, pan_number) VALUES
('E101', 'Priya Sharma', 'priya.sharma@nimbus.example', '+91 98765 43101', 'Engineering', 'Senior Engineer',   'Vikram Rao',  '2021-06-14', 1800000, 'ABCPS1101A'),
('E102', 'Rohan Mehta',  'rohan.mehta@nimbus.example',  '+91 98765 43102', 'Engineering', 'Software Engineer', 'Priya Sharma','2023-02-01', 1200000, 'ABCPM1102B'),
('E103', 'Ananya Iyer',  'ananya.iyer@nimbus.example',  '+91 98765 43103', 'HR',          'HR Executive',      'Meera Nair',  '2022-09-12',  900000, 'ABCPI1103C'),
('E104', 'Karan Verma',  'karan.verma@nimbus.example',  '+91 98765 43104', 'Finance',     'Accountant',        'Sunil Gupta', '2020-01-20', 1000000, 'ABCPV1104D'),
('E105', 'Sneha Reddy',  'sneha.reddy@nimbus.example',  '+91 98765 43105', 'IT',          'IT Support Engineer','Arjun Menon','2024-04-08',  800000, 'ABCPR1105E');

-- (employee, year, type, total, used)
INSERT INTO leave_balances (employee_id, leave_year, leave_type, total_days, used_days) VALUES
('E101', 2026, 'casual', 12, 3),  ('E101', 2026, 'sick', 10, 1), ('E101', 2026, 'earned', 15, 6),
('E102', 2026, 'casual', 12, 5),  ('E102', 2026, 'sick', 10, 2), ('E102', 2026, 'earned', 15, 4),   -- E102 left: casual 7, sick 8, earned 11
('E103', 2026, 'casual', 12, 8),  ('E103', 2026, 'sick', 10, 0), ('E103', 2026, 'earned', 15, 10),
('E104', 2026, 'casual', 12, 12), ('E104', 2026, 'sick', 10, 4), ('E104', 2026, 'earned', 15, 2),
('E105', 2026, 'casual', 12, 2),  ('E105', 2026, 'sick', 10, 5), ('E105', 2026, 'earned', 15, 0);

INSERT INTO tickets (employee_id, category, title, description, priority) VALUES
('E104', 'IT', 'Cannot connect to VPN', 'VPN client shows "authentication failed" since Monday.', 'P3');
