"""Database table definitions and mock data."""
from __future__ import annotations

TABLE_DEFINITIONS = {
    "TICKETS": """
        CREATE TABLE IF NOT EXISTS TICKETS (
            ticket_id TEXT PRIMARY KEY,
            priority TEXT NOT NULL,
            status TEXT NOT NULL,
            owner TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            created_date TEXT NOT NULL
        )
    """,
    "EMPLOYEE": """
        CREATE TABLE IF NOT EXISTS EMPLOYEE (
            employee_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            department TEXT NOT NULL,
            hire_date TEXT NOT NULL,
            project TEXT NOT NULL,
            skills TEXT NOT NULL
        )
    """,
    "PROJECTS": """
        CREATE TABLE IF NOT EXISTS PROJECTS (
            project_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            duration INTEGER NOT NULL,
            team TEXT NOT NULL,
            termination_date TEXT,
            has_open_tickets INTEGER NOT NULL,
            open_tickets INTEGER NOT NULL
        )
    """,
    "CLIENTS": """
        CREATE TABLE IF NOT EXISTS CLIENTS (
            client_id TEXT PRIMARY KEY,
            client_name TEXT NOT NULL,
            industry TEXT NOT NULL,
            country TEXT NOT NULL,
            account_manager TEXT NOT NULL,
            active_projects TEXT NOT NULL
        )
    """,
    "SKILL_CERTIFICATIONS": """
        CREATE TABLE IF NOT EXISTS SKILL_CERTIFICATIONS (
            certification_id TEXT PRIMARY KEY,
            employee_id TEXT NOT NULL,
            certification_name TEXT NOT NULL,
            provider TEXT NOT NULL,
            issue_date TEXT NOT NULL,
            expiration_date TEXT NOT NULL,
            FOREIGN KEY (employee_id) REFERENCES EMPLOYEE(employee_id)
        )
    """,
}

MOCK_DATA = {
    "TICKETS": [
        ("INC-1001", "Critical", "Open", "John Doe", "1001", "2026-08-01"),
        ("INC-1002", "High", "In Progress", "Maria Chen", "1002", "2026-08-02"),
        ("INC-1003", "Medium", "Open", "Luis Ramirez", "1003", "2026-08-03"),
        ("INC-1004", "Low", "Resolved", "Ana Smith", "1004", "2026-07-28"),
        ("INC-1005", "Critical", "In Progress", "John Doe", "1001", "2026-09-04"),
        ("INC-1006", "High", "Open", "David Lee", "1005", "2026-09-05"),
        ("INC-1007", "Medium", "Resolved", "Maria Chen", "1002", "2026-07-30"),
        ("INC-1008", "Low", "Open", "Luis Ramirez", "1003", "2026-08-06"),
        ("INC-1009", "Critical", "Open", "Ana Smith", "1004", "2026-09-06"),
        ("INC-1010", "Medium", "In Progress", "David Lee", "1005", "2026-08-01"),
    ],
    "EMPLOYEE": [
        ("1001", "John Doe", "IT", "2021-03-15", "Phoenix", "Python;SQL;Azure"),
        ("1002", "Maria Chen", "Finance", "2020-07-20", "Atlas", "Excel;Power BI;SQL"),
        ("1003", "Luis Ramirez", "IT", "2022-01-10", "Phoenix", "Python;Linux;Networking"),
        ("1004", "Ana Smith", "HR", "2019-11-05", "Orion", "Recruiting;Workday;Analytics"),
        ("1005", "David Lee", "IT", "2023-05-22", "Phoenix", "Java;AWS;Docker"),
        ("1006", "Sofia Patel", "Marketing", "2021-09-13", "Nova", "SEO;Content;Analytics"),
        ("1007", "Carlos Gomez", "Sales", "2018-06-18", "Orion", "CRM;Negotiation;Forecasting"),
        ("1008", "Emma Wilson", "IT", "2024-02-12", "Nova", "JavaScript;React;Testing"),
        ("1009", "Noah Brown", "Finance", "2022-08-29", "Atlas", "Accounting;Excel;Auditing"),
        ("1010", "Olivia Davis", "HR", "2020-04-27", "Orion", "Benefits;Compliance;Training"),
    ],
    "PROJECTS": [
        ("PRJ-001", "Phoenix", 18, "1001,1003,1005", None, 1, 5),
        ("PRJ-002", "Atlas", 12, "1002,1009", None, 1, 2),
        ("PRJ-003", "Orion", 24, "1004,1007,1010", "2026-12-31", 0, 0),
        ("PRJ-004", "Nova", 9, "1006,1008", None, 0, 0),
        ("PRJ-005", "Mercury", 15, "1001,1006", None, 1, 1),
        ("PRJ-006", "Summit", 20, "1003,1007", None, 1, 3),
        ("PRJ-007", "Harbor", 10, "1002,1004", "2026-10-15", 0, 0),
        ("PRJ-008", "Cedar", 14, "1005,1008", None, 1, 2),
        ("PRJ-009", "Vertex", 8, "1006,1009", "2026-09-30", 0, 0),
        ("PRJ-010", "Lumen", 16, "1007,1010", None, 1, 1),
    ],
    "CLIENTS": [
        ("CLI-001", "Northwind Health", "Healthcare", "United States", "Ana Smith", "Phoenix,Atlas"),
        ("CLI-002", "Contoso Retail", "Retail", "Canada", "Carlos Gomez", "Orion"),
        ("CLI-003", "Fabrikam Energy", "Energy", "Mexico", "Sofia Patel", "Nova,Mercury"),
        ("CLI-004", "Adventure Works", "Travel", "United Kingdom", "Carlos Gomez", "Summit"),
        ("CLI-005", "Tailspin Toys", "Manufacturing", "Germany", "Ana Smith", "Harbor"),
        ("CLI-006", "Wide World Importers", "Logistics", "Australia", "Sofia Patel", "Cedar"),
        ("CLI-007", "Blue Yonder", "Technology", "Japan", "Carlos Gomez", "Vertex"),
        ("CLI-008", "Litware", "Education", "France", "Ana Smith", "Lumen"),
        ("CLI-009", "A Datum", "Finance", "Brazil", "Sofia Patel", "Atlas"),
        ("CLI-010", "Proseware", "Media", "Spain", "Carlos Gomez", "Phoenix"),
    ],
    "SKILL_CERTIFICATIONS": [
        ("CERT-001", "1001", "Azure Administrator", "Microsoft", "2024-01-15", "2027-01-15"),
        ("CERT-002", "1002", "Power BI Data Analyst", "Microsoft", "2023-04-10", "2026-04-10"),
        ("CERT-003", "1003", "Network+", "CompTIA", "2025-02-20", "2028-02-20"),
        ("CERT-004", "1004", "Workday Pro", "Workday", "2024-06-05", "2027-06-05"),
        ("CERT-005", "1002", "AWS Developer", "Amazon", "2025-01-12", "2028-01-12"),
        ("CERT-006", "1006", "Google Analytics", "Google", "2024-09-09", "2026-09-09"),
        ("CERT-007", "1007", "Salesforce Administrator", "Salesforce", "2023-12-01", "2026-12-01"),
        ("CERT-008", "1008", "React Developer", "Meta", "2025-03-18", "2028-03-18"),
        ("CERT-009", "1009", "Certified Internal Auditor", "IIA", "2022-11-11", "2026-11-11"),
        ("CERT-010", "1010", "SHRM Certified Professional", "SHRM", "2024-08-22", "2027-08-22"),
    ],
}
