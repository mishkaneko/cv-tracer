import asyncio
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from main import process_and_export_cv
from tracker import db

app = FastAPI(title="CV Tracer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Content-Type"],
)

TRACKER_DIR = Path(__file__).parent / "tracker"
DASHBOARD_PATH = TRACKER_DIR / "dashboard.html"
FAVICON_PATH = TRACKER_DIR / "favicon.svg"


class JobData(BaseModel):
    title: str
    url: str
    text: str
    company: str | None = None
    platform: str | None = None


class GenerateResponse(BaseModel):
    status: str
    message: str
    docx_path: str
    application_id: str


class ApplicationUpdate(BaseModel):
    applied_at: str | None = None
    job_title: str | None = None
    company: str | None = None
    job_url: str | None = None
    job_description: str | None = None
    platform: Literal[
        "JobsDB",
        "LinkedIn",
        "Indeed",
        "CTGoodJobs",
        "Company Website",
        "Agent",
        "Referral",
        "Other",
    ] | None = None
    status: Literal[
        "saved",
        "applied",
        "interview",
        "offer",
        "rejected",
        "withdrawn",
    ] | None = None
    notes: str | None = None


class EventCreate(BaseModel):
    event_type: Literal[
        "application_sent",
        "interview",
        "email",
        "rejection",
        "offer",
        "note",
    ]
    event_date: str | None = None
    title: str | None = None
    questions_asked: str | None = None
    notes: str | None = None


@app.on_event("startup")
def startup() -> None:
    db.init_db()


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "CV Tracer is running.", "tracker": "/tracker"}


@app.get("/tracker")
def tracker_page() -> FileResponse:
    return FileResponse(DASHBOARD_PATH)


@app.get("/favicon.ico")
@app.get("/favicon.svg")
def favicon() -> FileResponse:
    return FileResponse(FAVICON_PATH, media_type="image/svg+xml")


@app.get("/api/summary")
def get_summary() -> dict:
    return db.get_summary()


@app.get("/api/upcoming")
def get_upcoming() -> list[dict]:
    return db.list_upcoming_events()


@app.get("/api/applications")
def get_applications() -> list[dict]:
    return db.list_applications()


@app.get("/api/applications/{application_id}")
def get_application(application_id: str) -> dict:
    try:
        return db.get_application(application_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.patch("/api/applications/{application_id}")
def patch_application(application_id: str, payload: ApplicationUpdate) -> dict:
    try:
        return db.update_application(
            application_id,
            **payload.model_dump(exclude_unset=True),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/applications/{application_id}")
def remove_application(application_id: str) -> dict[str, str]:
    try:
        db.delete_application(application_id)
        return {"status": "deleted"}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/applications/{application_id}/events")
def add_event(application_id: str, payload: EventCreate) -> dict:
    try:
        return db.create_event(application_id, **payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/applications/{application_id}/events/{event_id}")
def remove_event(application_id: str, event_id: str) -> dict[str, str]:
    try:
        application = db.get_application(application_id)
        if not any(event["id"] == event_id for event in application["events"]):
            raise HTTPException(status_code=404, detail="Event not found for application.")
        db.delete_event(event_id)
        return {"status": "deleted"}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/generate", response_model=GenerateResponse)
async def generate_cv(data: JobData) -> GenerateResponse:
    print(f"CV Tracer received job: {data.title} ({data.url})")

    try:
        docx_path = await asyncio.to_thread(process_and_export_cv, data.text)
        application = db.create_application(
            job_title=data.title,
            job_url=data.url,
            job_description=data.text,
            company=data.company,
            platform=data.platform,
            status="applied",
            docx_generated=True,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return GenerateResponse(
        status="success",
        message="Tailored CV saved and application tracked.",
        docx_path=docx_path,
        application_id=application["id"],
    )


if __name__ == "__main__":
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
