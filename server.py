import asyncio

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from main import process_and_export_cv

app = FastAPI(title="CV Tracer")

# Allows a browser bookmarklet on job sites to call this localhost server.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)


class JobData(BaseModel):
    title: str
    url: str
    text: str


class GenerateResponse(BaseModel):
    status: str
    message: str
    docx_path: str


@app.post("/generate", response_model=GenerateResponse)
async def generate_cv(data: JobData) -> GenerateResponse:
    print(f"CV Tracer received job: {data.title} ({data.url})")

    try:
        docx_path = await asyncio.to_thread(process_and_export_cv, data.text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return GenerateResponse(
        status="success",
        message="Tailored CV saved.",
        docx_path=docx_path,
    )


if __name__ == "__main__":
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
