"""Role → permission mapping. The single source of truth; seeded into the
roles table by migration and kept in sync by the seed script."""

ROLE_PERMISSIONS: dict[str, dict] = {
    "admin": {
        "description": "Manages users, rules and system configuration.",
        "permissions": [
            "cases:read", "cases:read_all", "documents:read", "documents:write",
            "audit:read", "jobs:read", "admin:manage",
        ],
    },
    "analyst": {
        "description": "Investigates assigned cases and proposes outcomes.",
        "permissions": ["cases:read", "cases:review", "documents:read", "documents:write", "jobs:read"],
    },
    "senior_reviewer": {
        "description": "Reviews escalations and closes high-risk cases.",
        "permissions": [
            "cases:read", "cases:read_all", "cases:review", "cases:close_escalated",
            "documents:read", "documents:write", "audit:read", "jobs:read",
        ],
    },
    "auditor": {
        "description": "Read-only access to cases, reports and audit history.",
        "permissions": ["cases:read", "cases:read_all", "documents:read", "audit:read"],
    },
}
