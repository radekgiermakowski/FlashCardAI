"""
Database module for SQLAlchemy engine, session management, and base model.

Uses SQLite for local storage. The engine and session factory are
created once and reused across the application via dependency injection.
"""

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import settings


# Create SQLAlchemy engine with SQLite
# check_same_thread=False is needed for FastAPI's async handling
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=settings.DEBUG,
)

# Enable foreign key enforcement for SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enable foreign key constraints on every new SQLite connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Session factory — produces new database sessions
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


class Base(DeclarativeBase):
    """
    Base class for all ORM models.

    All models inherit from this class to share the same
    metadata and engine binding.
    """
    pass


def get_db():
    """
    FastAPI dependency that provides a database session.

    Yields a session and ensures it is closed after the
    request completes, even if an error occurs.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Initialize the database by creating all tables.

    Call this on application startup to ensure the schema
    exists. Safe to call multiple times (uses CREATE IF NOT EXISTS).
    """
    Base.metadata.create_all(bind=engine)
    _run_lightweight_migrations()


def _run_lightweight_migrations():
    """
    Apply small backward-compatible schema updates for SQLite.

    This project does not use Alembic yet, so we keep minimal
    startup migrations here to preserve existing local databases.
    """
    with engine.begin() as conn:
        # Ensure cards.polish_meaning exists on older DB files.
        table_info = conn.exec_driver_sql("PRAGMA table_info(cards)").fetchall()
        columns = {row[1] for row in table_info}
        if "polish_meaning" not in columns:
            conn.exec_driver_sql(
                "ALTER TABLE cards ADD COLUMN polish_meaning TEXT DEFAULT ''"
            )

        # Normalize nullable leftovers to empty string for API consistency.
        conn.exec_driver_sql(
            "UPDATE cards SET polish_meaning = '' WHERE polish_meaning IS NULL"
        )

        # Ensure persistent Random Loop progress tables exist.
        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS learning_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                set_id INTEGER NOT NULL,
                mode VARCHAR(20) NOT NULL DEFAULT 'random_loop',
                status VARCHAR(20) NOT NULL DEFAULT 'in_progress',
                subset_size INTEGER NOT NULL DEFAULT 30,
                strategy VARCHAR(20) NOT NULL DEFAULT 'hybrid',
                mastery_rule VARCHAR(32) NOT NULL DEFAULT 'one_correct',
                active_subset_index INTEGER NOT NULL DEFAULT 0,
                active_round INTEGER NOT NULL DEFAULT 0,
                current_card_id INTEGER NULL,
                cards_total INTEGER NOT NULL DEFAULT 0,
                cards_mastered_total INTEGER NOT NULL DEFAULT 0,
                cards_remaining_total INTEGER NOT NULL DEFAULT 0,
                started_at DATETIME NULL,
                updated_at DATETIME NULL,
                finished_at DATETIME NULL,
                FOREIGN KEY(set_id) REFERENCES sets(id) ON DELETE CASCADE
            )
            """
        )
        conn.exec_driver_sql(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_progress_set_mode
            ON learning_progress (set_id, mode)
            """
        )

        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS learning_progress_cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                progress_id INTEGER NOT NULL,
                card_id INTEGER NOT NULL,
                stage VARCHAR(20) NOT NULL DEFAULT 'pending',
                subset_index INTEGER NULL,
                round_seen BOOLEAN NOT NULL DEFAULT 0,
                round_failed BOOLEAN NOT NULL DEFAULT 0,
                round_order INTEGER NULL,
                success_count INTEGER NOT NULL DEFAULT 0,
                fail_count INTEGER NOT NULL DEFAULT 0,
                last_answer_at DATETIME NULL,
                updated_at DATETIME NULL,
                FOREIGN KEY(progress_id) REFERENCES learning_progress(id) ON DELETE CASCADE,
                FOREIGN KEY(card_id) REFERENCES cards(id) ON DELETE CASCADE
            )
            """
        )
        conn.exec_driver_sql(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_progress_cards_progress_card
            ON learning_progress_cards (progress_id, card_id)
            """
        )

        # Ensure sessions.progress_id exists for linking analytics to progress.
        sessions_info = conn.exec_driver_sql("PRAGMA table_info(sessions)").fetchall()
        session_columns = {row[1] for row in sessions_info}
        if "progress_id" not in session_columns:
            conn.exec_driver_sql(
                "ALTER TABLE sessions ADD COLUMN progress_id INTEGER"
            )
