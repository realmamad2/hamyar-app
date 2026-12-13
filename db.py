"""SQLite database layer for Hamyar (FastAPI port).

Schema mirrors prisma/schema.prisma one-to-one (table names, columns, indexes,
foreign keys). Uses the stdlib sqlite3 driver so no ORM is required.

A connection is opened per request via the :func:`db_conn` context manager; it
commits on clean exit and rolls back on exception, which naturally provides the
``$transaction`` semantics the original Prisma code relied on for the multi-step
flows (verification approve/reject, invitation accept, license redeem).
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from . import constants


def _db_path() -> str:
    """Resolve the SQLite file path from DATABASE_URL (sqlite:///path) or default."""
    url = os.environ.get("DATABASE_URL", "sqlite:///db/hamyar.db")
    if url.startswith("sqlite:///"):
        path = url[len("sqlite:///"):]
    elif url.startswith("file:"):
        # Prisma-style "file:/abs/path.db"
        path = url[len("file:"):]
        path = path.lstrip("/")
        path = "/" + path
    else:
        path = url
    # Make the parent directory exist (relative paths resolve against the
    # process CWD, which for the dev server is the project root).
    Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
    return path


DB_PATH = _db_path()


SCHEMA = """
CREATE TABLE IF NOT EXISTS "User" (
    "id"                 TEXT PRIMARY KEY NOT NULL,
    "email"              TEXT NOT NULL UNIQUE,
    "password"           TEXT NOT NULL,
    "name"               TEXT NOT NULL,
    "grade"              TEXT,
    "goal"               TEXT,
    "bio"                TEXT,
    "skills"             TEXT NOT NULL DEFAULT '',
    "canAsk"             INTEGER NOT NULL DEFAULT 1,
    "canHelp"            INTEGER NOT NULL DEFAULT 0,
    "commitmentAccepted" INTEGER NOT NULL DEFAULT 0,
    "avatar"             TEXT,
    "age"                INTEGER,
    "isKonkurMentor"     INTEGER NOT NULL DEFAULT 0,
    "verified"           INTEGER NOT NULL DEFAULT 0,
    "lastSeenAt"         TEXT NOT NULL,
    "createdAt"          TEXT NOT NULL,
    "updatedAt"          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS "User_canHelp_idx" ON "User"("canHelp");
CREATE INDEX IF NOT EXISTS "User_isKonkurMentor_idx" ON "User"("isKonkurMentor");
CREATE INDEX IF NOT EXISTS "User_verified_idx" ON "User"("verified");
CREATE INDEX IF NOT EXISTS "User_name_idx" ON "User"("name");

CREATE TABLE IF NOT EXISTS "Request" (
    "id"          TEXT PRIMARY KEY NOT NULL,
    "title"       TEXT NOT NULL,
    "description" TEXT NOT NULL,
    "category"    TEXT NOT NULL,
    "costType"    TEXT NOT NULL DEFAULT 'free',
    "status"      TEXT NOT NULL DEFAULT 'open',
    "sessionUrl"  TEXT,
    "ownerId"     TEXT NOT NULL,
    "helperId"    TEXT,
    "isListed"    INTEGER NOT NULL DEFAULT 1,
    "featured"    INTEGER NOT NULL DEFAULT 0,
    "blockedById" TEXT,
    "createdAt"   TEXT NOT NULL,
    "updatedAt"   TEXT NOT NULL,
    FOREIGN KEY ("ownerId")     REFERENCES "User"("id") ON DELETE CASCADE,
    FOREIGN KEY ("helperId")    REFERENCES "User"("id") ON DELETE SET NULL,
    FOREIGN KEY ("blockedById") REFERENCES "User"("id") ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS "Request_status_idx"    ON "Request"("status");
CREATE INDEX IF NOT EXISTS "Request_category_idx"  ON "Request"("category");
CREATE INDEX IF NOT EXISTS "Request_featured_idx"  ON "Request"("featured");
CREATE INDEX IF NOT EXISTS "Request_isListed_idx"  ON "Request"("isListed");
CREATE INDEX IF NOT EXISTS "Request_ownerId_idx"   ON "Request"("ownerId");
CREATE INDEX IF NOT EXISTS "Request_helperId_idx"  ON "Request"("helperId");

CREATE TABLE IF NOT EXISTS "Message" (
    "id"             TEXT PRIMARY KEY NOT NULL,
    "requestId"      TEXT NOT NULL,
    "fromId"         TEXT NOT NULL,
    "body"           TEXT,
    "link"           TEXT,
    "attachmentUrl"  TEXT,
    "attachmentName" TEXT,
    "attachmentSize" INTEGER,
    "createdAt"      TEXT NOT NULL,
    FOREIGN KEY ("requestId") REFERENCES "Request"("id") ON DELETE CASCADE,
    FOREIGN KEY ("fromId")    REFERENCES "User"("id")    ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "Message_requestId_createdAt_idx" ON "Message"("requestId", "createdAt");

CREATE TABLE IF NOT EXISTS "Review" (
    "id"        TEXT PRIMARY KEY NOT NULL,
    "requestId" TEXT NOT NULL,
    "fromId"    TEXT NOT NULL,
    "toId"      TEXT NOT NULL,
    "rating"    INTEGER NOT NULL,
    "comment"   TEXT,
    "createdAt" TEXT NOT NULL,
    FOREIGN KEY ("requestId") REFERENCES "Request"("id") ON DELETE CASCADE,
    FOREIGN KEY ("fromId")    REFERENCES "User"("id")    ON DELETE CASCADE,
    FOREIGN KEY ("toId")      REFERENCES "User"("id")    ON DELETE CASCADE,
    UNIQUE ("requestId")
);
CREATE INDEX IF NOT EXISTS "Review_toId_idx" ON "Review"("toId");

CREATE TABLE IF NOT EXISTS "HelpInvitation" (
    "id"          TEXT PRIMARY KEY NOT NULL,
    "requestId"   TEXT NOT NULL,
    "requesterId" TEXT NOT NULL,
    "helperId"    TEXT NOT NULL,
    "status"      TEXT NOT NULL DEFAULT 'pending',
    "message"     TEXT,
    "createdAt"   TEXT NOT NULL,
    "respondedAt" TEXT,
    FOREIGN KEY ("requestId")   REFERENCES "Request"("id") ON DELETE CASCADE,
    FOREIGN KEY ("requesterId") REFERENCES "User"("id")    ON DELETE CASCADE,
    FOREIGN KEY ("helperId")    REFERENCES "User"("id")    ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "HelpInvitation_helperId_status_idx"    ON "HelpInvitation"("helperId", "status");
CREATE INDEX IF NOT EXISTS "HelpInvitation_requesterId_helperId_idx" ON "HelpInvitation"("requesterId", "helperId");

CREATE TABLE IF NOT EXISTS "Notification" (
    "id"           TEXT PRIMARY KEY NOT NULL,
    "userId"       TEXT NOT NULL,
    "type"         TEXT NOT NULL,
    "title"        TEXT NOT NULL,
    "body"         TEXT,
    "requestId"    TEXT,
    "invitationId" TEXT,
    "read"         INTEGER NOT NULL DEFAULT 0,
    "createdAt"    TEXT NOT NULL,
    FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "Notification_userId_read_idx"      ON "Notification"("userId", "read");
CREATE INDEX IF NOT EXISTS "Notification_userId_createdAt_idx" ON "Notification"("userId", "createdAt");

CREATE TABLE IF NOT EXISTS "License" (
    "id"           TEXT PRIMARY KEY NOT NULL,
    "code"         TEXT NOT NULL UNIQUE,
    "planType"     TEXT NOT NULL,
    "durationDays" INTEGER NOT NULL,
    "status"       TEXT NOT NULL DEFAULT 'unused',
    "redeemedById" TEXT,
    "redeemedAt"   TEXT,
    "expiresAt"    TEXT,
    "createdAt"    TEXT NOT NULL,
    FOREIGN KEY ("redeemedById") REFERENCES "User"("id") ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS "License_code_idx"   ON "License"("code");
CREATE INDEX IF NOT EXISTS "License_status_idx" ON "License"("status");

CREATE TABLE IF NOT EXISTS "UserPlan" (
    "id"        TEXT PRIMARY KEY NOT NULL,
    "userId"    TEXT NOT NULL,
    "planType"  TEXT NOT NULL,
    "expiresAt" TEXT NOT NULL,
    "licenseId" TEXT,
    "createdAt" TEXT NOT NULL,
    FOREIGN KEY ("userId")    REFERENCES "User"("id")    ON DELETE CASCADE,
    FOREIGN KEY ("licenseId") REFERENCES "License"("id") ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS "UserPlan_userId_planType_idx" ON "UserPlan"("userId", "planType");
CREATE INDEX IF NOT EXISTS "UserPlan_expiresAt_idx"       ON "UserPlan"("expiresAt");

CREATE TABLE IF NOT EXISTS "Verification" (
    "id"          TEXT PRIMARY KEY NOT NULL,
    "userId"      TEXT NOT NULL UNIQUE,
    "idCardImage" TEXT NOT NULL,
    "note"        TEXT,
    "status"      TEXT NOT NULL DEFAULT 'pending',
    "submittedAt" TEXT NOT NULL,
    "reviewedAt"  TEXT,
    FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "Verification_status_idx" ON "Verification"("status");

CREATE TABLE IF NOT EXISTS "Suggestion" (
    "id"        TEXT PRIMARY KEY NOT NULL,
    "userId"    TEXT NOT NULL,
    "text"      TEXT NOT NULL,
    "createdAt" TEXT NOT NULL,
    FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS "Suggestion_userId_idx" ON "Suggestion"("userId");
"""


def connect() -> sqlite3.Connection:
    """Open a fresh connection configured for Hamyar (Row factory + FKs on)."""
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Match Prisma's default isolation: DML auto-starts a transaction.
    conn.isolation_level = ""  # autocommit OFF until explicit commit (default Python behavior)
    return conn


@contextmanager
def db_conn() -> Iterator[sqlite3.Connection]:
    """Yield a connection, commit on success, rollback + close otherwise."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create all tables and indexes if they do not yet exist."""
    with db_conn() as conn:
        conn.executescript(SCHEMA)
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")


# Re-export so ``from app.db import constants`` style imports work in scripts.
__all__ = ["DB_PATH", "connect", "db_conn", "init_db", "constants"]
