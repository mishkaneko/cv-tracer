import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

DB_PATH = os.path.join("data", "applications.db")
HK_TZ = ZoneInfo("Asia/Hong_Kong")

APPLICATION_STATUSES = (
    "saved",
    "applied",
    "interview",
    "offer",
    "rejected",
    "withdrawn",
)

EVENT_TYPES = (
    "application_sent",
    "interview",
    "email",
    "rejection",
    "offer",
    "note",
)

UPCOMING_EVENT_TYPES = ("interview",)

PLATFORMS = (
    "JobsDB",
    "LinkedIn",
    "Indeed",
    "CTGoodJobs",
    "Company Website",
    "Agent",
    "Referral",
    "Other",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def hong_kong_now() -> str:
    """Return current Hong Kong datetime as 'YYYY-MM-DD HH:MM'."""
    return datetime.now(HK_TZ).strftime("%Y-%m-%d %H:%M")


def today() -> str:
    return datetime.now(HK_TZ).strftime("%Y-%m-%d")


def normalize_hkt_datetime(value: str | None, fallback: str | None = None) -> str:
    """Normalize assorted date/time inputs into 'YYYY-MM-DD HH:MM' (Hong Kong time)."""
    if not value or not str(value).strip():
        return fallback or hong_kong_now()

    raw = str(value).strip().replace(" HKT", "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", raw):
        return raw
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}$", raw):
        return f"{raw} 00:00"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?", raw):
        return raw.replace("T", " ")[:16]
    return raw


def parse_hkt_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip().replace(" HKT", "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}$", raw):
        # Date-only events stay visible through the whole day.
        return datetime.strptime(raw, "%Y-%m-%d").replace(
            hour=23, minute=59, tzinfo=HK_TZ
        )
    try:
        dt = datetime.strptime(raw.replace("T", " ")[:16], "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=HK_TZ)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(HK_TZ)
    except ValueError:
        return None


def detect_platform(url: str, explicit: str | None = None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()

    host = urlparse(url).hostname or ""
    host = host.lower()

    if "jobsdb.com" in host:
        return "JobsDB"
    if "linkedin.com" in host:
        return "LinkedIn"
    if "indeed.com" in host:
        return "Indeed"
    if "ctgoodjobs" in host:
        return "CTGoodJobs"
    if any(token in host for token in ("greenhouse.io", "lever.co", "workday", "ashbyhq.com", "bamboohr")):
        return "Company Website"
    return "Other"


def guess_company_from_title(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", title.strip())
    if not cleaned:
        return ""

    junk = {
        "linkedin",
        "linkedin jobs",
        "indeed",
        "jobs",
        "jobsdb",
        "jobsdb hong kong",
        "seek",
    }

    for sep in (" | ", " – ", " — ", " - ", " at "):
        if sep in cleaned:
            parts = [part.strip() for part in cleaned.split(sep) if part.strip()]
            if len(parts) >= 2:
                for candidate in reversed(parts[1:]):
                    lowered = candidate.lower()
                    if lowered not in junk and "jobsdb" not in lowered:
                        return candidate

    return ""


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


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
            CREATE INDEX IF NOT EXISTS idx_events_event_date
                ON application_events(event_date);
            """
        )
        _ensure_column(conn, "applications", "platform", "TEXT")
        # Backfill platform from job URL for older rows.
        rows = conn.execute(
            "SELECT id, job_url, platform FROM applications WHERE platform IS NULL OR platform = ''"
        ).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE applications SET platform = ? WHERE id = ?",
                (detect_platform(row["job_url"]), row["id"]),
            )
        conn.commit()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def create_application(
    *,
    job_title: str,
    job_url: str,
    job_description: str,
    company: str | None = None,
    platform: str | None = None,
    status: str = "applied",
    notes: str | None = None,
    docx_generated: bool = False,
    applied_at: str | None = None,
) -> dict[str, Any]:
    init_db()
    application_id = uuid.uuid4().hex
    timestamp = utc_now()
    resolved_company = (company or guess_company_from_title(job_title)).strip() or None
    resolved_platform = detect_platform(job_url, platform)

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO applications (
                id, created_at, updated_at, applied_at, job_title, company,
                job_url, job_description, status, notes, docx_generated, platform
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                application_id,
                timestamp,
                timestamp,
                normalize_hkt_datetime(applied_at),
                job_title.strip(),
                resolved_company,
                job_url.strip(),
                job_description.strip(),
                status,
                notes,
                int(docx_generated),
                resolved_platform,
            ),
        )
        conn.commit()

    return get_application(application_id)


def delete_application(application_id: str) -> None:
    init_db()
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM applications WHERE id = ?",
            (application_id,),
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise KeyError(f"Application '{application_id}' not found.")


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
        "platform",
    }
    updates = {key: value for key, value in fields.items() if key in allowed and value is not None}

    if "status" in updates and updates["status"] not in APPLICATION_STATUSES:
        raise ValueError(f"Invalid status: {updates['status']}")
    if "platform" in updates and updates["platform"] not in PLATFORMS:
        raise ValueError(f"Invalid platform: {updates['platform']}")
    if "applied_at" in updates:
        updates["applied_at"] = normalize_hkt_datetime(updates["applied_at"])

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
    normalized_event_date = normalize_hkt_datetime(event_date, fallback=hong_kong_now())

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
                normalized_event_date,
                title,
                questions_asked,
                notes,
                timestamp,
            ),
        )

        # Keep application status aligned with interview progress.
        if event_type == "interview":
            conn.execute(
                "UPDATE applications SET status = ?, updated_at = ? WHERE id = ? AND status IN ('saved', 'applied')",
                ("interview", timestamp, application_id),
            )
        else:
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


def list_upcoming_events(limit: int = 20) -> list[dict[str, Any]]:
    """Return upcoming interviews with application context."""
    init_db()
    now = datetime.now(HK_TZ)
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                e.*,
                a.job_title,
                a.company,
                a.platform,
                a.status AS application_status,
                a.job_url
            FROM application_events e
            JOIN applications a ON a.id = e.application_id
            WHERE e.event_type = 'interview'
            ORDER BY e.event_date ASC
            """
        ).fetchall()

    upcoming = []
    for row in rows:
        event = row_to_dict(row)
        event_dt = parse_hkt_datetime(event.get("event_date"))
        if event_dt is None or event_dt < now:
            continue
        upcoming.append(event)
        if len(upcoming) >= limit:
            break
    return upcoming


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
    platform_counts: dict[str, int] = {}
    for application in applications:
        status_counts[application["status"]] = status_counts.get(application["status"], 0) + 1
        platform = application.get("platform") or "Other"
        platform_counts[platform] = platform_counts.get(platform, 0) + 1

    applied_count = len(applications)
    interview_count = status_counts["interview"] + status_counts["offer"]
    offer_count = status_counts["offer"]
    rejected_count = status_counts["rejected"]

    return {
        "total": applied_count,
        "status_counts": status_counts,
        "platform_counts": platform_counts,
        "interview_count": interview_count,
        "offer_count": offer_count,
        "rejected_count": rejected_count,
        "interview_rate": round(interview_count / applied_count, 2) if applied_count else 0,
        "upcoming_count": len(list_upcoming_events()),
    }
