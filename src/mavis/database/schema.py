"""The tables, as a list of upgrades from one version to the next."""

# Upgrade N turns version N - 1 into version N. Never edit or reorder one that is already on
# someone's computer: add another to the end.
UPGRADES: tuple[tuple[str, ...], ...] = (
    # 1: what version 0.2.0 of Mavis made, without giving it a number. "IF NOT EXISTS" leaves
    # those tables as they are, and creates them for a new user.
    (
        """
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            memory_type TEXT DEFAULT 'general',
            importance INTEGER DEFAULT 1,
            embedding TEXT,
            is_permanent INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            preference_key TEXT NOT NULL UNIQUE,
            preference_value TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS action_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL,
            at TEXT NOT NULL,
            stage TEXT NOT NULL,
            summary TEXT NOT NULL,
            message TEXT NOT NULL,
            steps TEXT NOT NULL,
            member_id TEXT,
            method TEXT NOT NULL,
            confidence REAL NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS action_events_by_request ON action_events (request_id)",
    ),
    # 2: what chose each action. Older records do not know, so theirs stays empty.
    ("ALTER TABLE action_events ADD COLUMN source TEXT",),
)
