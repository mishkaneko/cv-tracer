import os
import re
import sqlite3
import uuid
from datetime import date, datetime, timezone
from typing import Any

DB_PATH = os.path.join("data", "applications.db")

APPLICATION_STATUSES = (
    "saved",
    "applied",
    "phone_screen",
    "interview",
    "offer",
    "rejected",
    "withdrawn",
)

EVENT_TYPES = (
    "application_sent",
    "phone_call",
    "interview",
    "email",
    "rejection",
    "offer",
    "note",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return date.today().isoformat()


def guess_company_from_title(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", title.strip())
    if not cleaned:
        return ""

    for sep in (" | ", " - ", " at "):
        if sep in cleaned:
            parts = [part.strip() for part in cleaned.split(sep) if part.strip()]
            if len(parts) >= 2:
                candidate = parts[1]
                lowered = candidate.lower()
                if lowered not in {"linkedin", "linkedin jobs", "indeed", "jobs"}:
                    return candidate

    return ""


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                applied_at TEXT NOT NULL,
                job_title TEXT NOT NULL,
                company TEXT,
                job_url TEXT NOT NULL,
                job_description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'applied',
                notes TEXT,
                docx_generated INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS application_events (
                id TEXT PRIMARY KEY,
                application_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_date TEXT NOT NULL,
                title TEXT,
                questions_asked TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (application_id) REFERENCES applications(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_applications_status
                ON applications(status);
            CREATE INDEX IF NOT EXISTS idx_applications_applied_at
                ON applications(applied_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_application_id
                ON application_events(application_id);
            """
        )


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def create_application(
    *,
    job_title: str,
    job_url: str,
    job_description: str,
    company: str | None = None,
    status: str = "applied",
    notes: str | None = None,
    docx_generated: bool = False,
    applied_at: str | None = None,
) -> dict[str, Any]:
    init_db()
    application_id = uuid.uuid4().hex
    timestamp = utc_now()
    resolved_company = (company or guess_company_from_title(job_title)).strip() or None

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO applications (
                id, created_at, updated_at, applied_at, job_title, company,
                job_url, job_description, status, notes, docx_generated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                application_id,
                timestamp,
                timestamp,
                applied_at or today(),
                job_title.strip(),
                resolved_company,
                job_url.strip(),
                job_description.strip(),
                status,
                notes,
                int(docx_generated),
            ),
        )
        conn.commit()

    return get_application(application_id)


def list_applications() -> list[dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT a.*, COUNT(e.id) AS event_count
            FROM applications a
            LEFT JOIN application_events e ON e.application_id = a.id
            GROUP BY a.id
            ORDER BY a.applied_at DESC, a.created_at DESC
            """
        ).fetchall()

    applications = []
    for row in rows:
        application = row_to_dict(row)
        application["events"] = list_events(application["id"])
        applications.append(application)
    return applications


def get_application(application_id: str) -> dict[str, Any]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()

    if row is None:
        raise KeyError(f"Application '{application_id}' not found.")

    application = row_to_dict(row)
    application["events"] = list_events(application_id)
    return application


def update_application(application_id: str, **fields: Any) -> dict[str, Any]:
    init_db()
    allowed = {
        "applied_at",
        "job_title",
        "company",
        "job_url",
        "job_description",
        "status",
        "notes",
    }
    updates = {key: value for key, value in fields.items() if key in allowed and value is not None}

    if "status" in updates and updates["status"] not in APPLICATION_STATUSES:
        raise ValueError(f"Invalid status: {updates['status']}")

    if not updates:
        return get_application(application_id)

    updates["updated_at"] = utc_now()
    assignments = ", ".join(f"{column} = ?" for column in updates)
    values = list(updates.values()) + [application_id]

    with get_connection() as conn:
        cursor = conn.execute(
            f"UPDATE applications SET {assignments} WHERE id = ?",
            values,
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise KeyError(f"Application '{application_id}' not found.")

    return get_application(application_id)


def create_event(
    application_id: str,
    *,
    event_type: str,
    event_date: str | None = None,
    title: str | None = None,
    questions_asked: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    init_db()
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Invalid event type: {event_type}")

    event_id = uuid.uuid4().hex
    timestamp = utc_now()

    with get_connection() as conn:
        exists = conn.execute(
            "SELECT 1 FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()
        if exists is None:
            raise KeyError(f"Application '{application_id}' not found.")

        conn.execute(
            """
            INSERT INTO application_events (
                id, application_id, event_type, event_date, title,
                questions_asked, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                application_id,
                event_type,
                event_date or today(),
                title,
                questions_asked,
                notes,
                timestamp,
            ),
        )
        conn.execute(
            "UPDATE applications SET updated_at = ? WHERE id = ?",
            (timestamp, application_id),
        )
        conn.commit()

    return get_event(event_id)


def list_events(application_id: str) -> list[dict[str, Any]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM application_events
            WHERE application_id = ?
            ORDER BY event_date DESC, created_at DESC
            """,
            (application_id,),
        ).fetchall()
    return [row_to_dict(row) for row in rows]


def get_event(event_id: str) -> dict[str, Any]:
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM application_events WHERE id = ?",
            (event_id,),
        ).fetchone()
    if row is None:
        raise KeyError(f"Event '{event_id}' not found.")
    return row_to_dict(row)


def delete_event(event_id: str) -> None:
    init_db()
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM application_events WHERE id = ?",
            (event_id,),
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise KeyError(f"Event '{event_id}' not found.")


def get_summary() -> dict[str, Any]:
    init_db()
    applications = list_applications()
    status_counts = {status: 0 for status in APPLICATION_STATUSES}
    for application in applications:
        status_counts[application["status"]] = status_counts.get(application["status"], 0) + 1

    applied_count = len(applications)
    interview_count = status_counts["interview"] + status_counts["offer"]
    phone_count = status_counts["phone_screen"]
    offer_count = status_counts["offer"]
    rejected_count = status_counts["rejected"]

    return {
        "total": applied_count,
        "status_counts": status_counts,
        "phone_screen_count": phone_count,
        "interview_count": interview_count,
        "offer_count": offer_count,
        "rejected_count": rejected_count,
        "interview_rate": round(interview_count / applied_count, 2) if applied_count else 0,
    }
