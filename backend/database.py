
import sqlite3
from pathlib import Path

# Store the database alongside this Python file.
DB_PATH = Path(__file__).resolve().parent / "chatbot.db"


def get_connection():
    """Create a connection to the SQLite database."""
    connection = sqlite3.connect(DB_PATH)

    # Enforce foreign-key relationships in SQLite.
    connection.execute("PRAGMA foreign_keys = ON")

    # Allow columns to be accessed by name as well as index.
    connection.row_factory = sqlite3.Row

    return connection


def init_db():
    """Create the required tables if they do not exist."""

    with get_connection() as connection:
        # One row represents one conversation.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Each conversation can contain multiple messages.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL
                    CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (conversation_id)
                    REFERENCES conversations(id)
                    ON DELETE CASCADE
            )
        """)

        # Add context-management columns to existing databases if missing.
        conversation_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(conversations)").fetchall()
        }

        if "context_summary" not in conversation_columns:
            connection.execute("""
                ALTER TABLE conversations
                ADD COLUMN context_summary TEXT NOT NULL DEFAULT ''
            """)

        if "summary_through_message_id" not in conversation_columns:
            connection.execute("""
                ALTER TABLE conversations
                ADD COLUMN summary_through_message_id INTEGER NOT NULL DEFAULT 0
            """)

        # Speed up retrieval of messages for a conversation.
        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_messages_conversation_id
            ON messages(conversation_id)
        """)

        # Store uploaded documents independently from chat conversations.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL UNIQUE,
                uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                page_count INTEGER NOT NULL DEFAULT 0,
                character_count INTEGER NOT NULL DEFAULT 0
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                content TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                UNIQUE(document_id, chunk_index)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_document_chunks_document_id
            ON document_chunks(document_id)
        """)

    print(f"Database initialized at: {DB_PATH}")



def create_conversation(title="New Chat"):
    """Create a new conversation and return its ID."""

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO conversations (title)
            VALUES (?)
            """,
            (title,)
        )

        return cursor.lastrowid


def get_conversations():
    """Return all conversations ordered by most recently updated."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM conversations
            ORDER BY updated_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_conversation_messages(conversation_id):
    """Return all messages belonging to a conversation."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,)
        ).fetchall()

    return [dict(row) for row in rows]


def update_conversation_title(conversation_id, title):
    """Update a conversation title. Return True if a row was updated."""
    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE conversations
            SET title = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (title, conversation_id)
        )
        return cursor.rowcount > 0


def delete_conversation(conversation_id):
    """Delete a conversation; related messages are removed by ON DELETE CASCADE."""
    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,)
        )
        return cursor.rowcount > 0



def get_context_summary(conversation_id):
    """Return a conversation's saved summary and the last message it covers."""
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT context_summary, summary_through_message_id
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,)
        ).fetchone()

    if row is None:
        return {"context_summary": "", "summary_through_message_id": 0}

    return {
        "context_summary": row["context_summary"] or "",
        "summary_through_message_id": row["summary_through_message_id"] or 0,
    }


def save_context_summary(conversation_id, summary, through_message_id):
    """Save a compact summary and the ID of the last message it includes."""
    with get_connection() as connection:
        connection.execute(
            """
            UPDATE conversations
            SET context_summary = ?,
                summary_through_message_id = ?
            WHERE id = ?
            """,
            (summary, through_message_id, conversation_id)
        )



def create_document(original_filename, stored_filename, page_count, character_count, chunks):
    """Save document metadata and extracted text chunks; return its database ID."""
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO documents
                (original_filename, stored_filename, page_count, character_count)
            VALUES (?, ?, ?, ?)
            """,
            (original_filename, stored_filename, page_count, character_count)
        )
        document_id = cursor.lastrowid
        connection.executemany(
            """
            INSERT INTO document_chunks (document_id, chunk_index, page_number, content)
            VALUES (?, ?, ?, ?)
            """,
            [
                (document_id, index, page_number, content)
                for index, (page_number, content) in enumerate(chunks)
            ]
        )
        return document_id


def get_documents():
    """Return uploaded document metadata, newest first."""
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT d.id, d.original_filename, d.uploaded_at, d.page_count,
                   d.character_count, COUNT(c.id) AS chunk_count
            FROM documents AS d
            LEFT JOIN document_chunks AS c ON c.document_id = d.id
            GROUP BY d.id
            ORDER BY d.uploaded_at DESC, d.id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]
