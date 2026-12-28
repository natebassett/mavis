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
    # 3: whose each memory is, how Mavis was told and when it ends. The table is made again so
    # that no memory can ever be saved without a person. Until now only the owner had any.
    (
        """
        CREATE TABLE new_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT NOT NULL,
            content TEXT NOT NULL,
            memory_type TEXT NOT NULL,
            importance INTEGER NOT NULL,
            is_permanent INTEGER NOT NULL,
            source TEXT NOT NULL,
            ends_on TEXT,
            embedding TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        INSERT INTO new_memories
        SELECT id, 'mavis-owner', content, COALESCE(memory_type, 'general'),
            COALESCE(importance, 1), COALESCE(is_permanent, 0), 'unknown', NULL, embedding,
            COALESCE(created_at, CURRENT_TIMESTAMP),
            COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)
        FROM memories
        """,
        "DROP TABLE memories",
        "ALTER TABLE new_memories RENAME TO memories",
        # Holds a row while erased text may still be somewhere in the files.
        "CREATE TABLE erasing (id INTEGER PRIMARY KEY CHECK (id = 1))",
    ),
    # 4: reminders. Repeating ones also keep the time on the clock, because the UTC time of
    # "every day at 8" moves when the clocks change.
    (
        """
        CREATE TABLE reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT NOT NULL,
            text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 200),
            due TEXT NOT NULL,
            repeat TEXT,
            wall TEXT
        )
        """,
        "CREATE INDEX reminders_by_member_and_due ON reminders (member_id, due, id)",
    ),
    # 5: whose each preference is. Until now only the owner had any. Keys that are no longer
    # preferences are kept, but never shown.
    (
        """
        CREATE TABLE new_preferences (
            member_id TEXT NOT NULL,
            preference_key TEXT NOT NULL,
            preference_value TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (member_id, preference_key)
        )
        """,
        """
        INSERT INTO new_preferences
        SELECT 'mavis-owner', preference_key, preference_value,
            COALESCE(created_at, CURRENT_TIMESTAMP),
            COALESCE(updated_at, created_at, CURRENT_TIMESTAMP)
        FROM preferences
        """,
        "DROP TABLE preferences",
        "ALTER TABLE new_preferences RENAME TO preferences",
    ),
    # 6: routines. Each step also keeps what its device was like, so that a change is noticed.
    (
        """
        CREATE TABLE routines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phrase TEXT NOT NULL UNIQUE,
            steps TEXT NOT NULL,
            taught_by TEXT NOT NULL,
            taught_at TEXT NOT NULL
        )
        """,
    ),
    # 7: learning from habits. Nobody is learned from without a row that says so.
    (
        """
        CREATE TABLE habit_settings (
            member_id TEXT PRIMARY KEY,
            is_on INTEGER NOT NULL,
            learn_from TEXT
        )
        """,
        """
        CREATE TABLE habit_suggestions (
            member_id TEXT NOT NULL,
            steps TEXT NOT NULL,
            days INTEGER NOT NULL,
            answer TEXT NOT NULL,
            at TEXT NOT NULL,
            PRIMARY KEY (member_id, steps)
        )
        """,
    ),
    # 8: the places each person added to search, and the files in them. The searchable words
    # are in a table made when first needed, because not every SQLite can make it.
    (
        """
        CREATE TABLE document_places (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id TEXT NOT NULL,
            path TEXT NOT NULL,
            UNIQUE (member_id, path)
        )
        """,
        """
        CREATE TABLE document_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            place_id INTEGER NOT NULL,
            path TEXT NOT NULL,
            size INTEGER NOT NULL,
            modified INTEGER NOT NULL,
            has_words INTEGER NOT NULL,
            UNIQUE (place_id, path)
        )
        """,
    ),
)
