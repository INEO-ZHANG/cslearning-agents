from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.data.cache import build_cache
from app.data.repository import InMemoryRepository
from app.data.persistent_repository import PostgresRepository
from app.graphs.workflows import WorkflowEngine
from app.models import (
    LEARNING_THEMES,
    ContentUploadRequest,
    ExerciseSubmissionRequest,
    GenerateExerciseRequest,
    GenerateRecommendationsRequest,
    TutorAskRequest,
)
from app.services.content_fetcher import ContentFetchError
from app.services.embedding_model import build_embedding_model
from app.services.teaching_model import build_teaching_model
from app.settings import get_settings

settings = get_settings()
embedding_model = build_embedding_model(settings)


def build_repository():
    if settings.storage_backend == "memory":
        return InMemoryRepository(embedding_model=embedding_model)

    cache = build_cache(settings)
    try:
        return PostgresRepository(
            settings.postgres_url,
            embedding_model=embedding_model,
            cache=cache,
        )
    except Exception:
        if settings.storage_fallback_to_memory:
            return InMemoryRepository(embedding_model=embedding_model)
        raise


repository = build_repository()
teaching_model = build_teaching_model(settings)
workflow_engine = WorkflowEngine(repository, teaching_model=teaching_model)
app = FastAPI(title="CS Learning Companion API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def sse_event(event: str, payload: object) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.get("/api/health")
def healthcheck() -> dict[str, str]:
    llm_backend = "openai" if settings.openai_api_key else "mock"
    return {
        "status": "ok",
        "model_backend": llm_backend,
        "model": settings.openai_model,
        "embedding_backend": embedding_model.backend,
        "embedding_model": embedding_model.model_name,
        "storage_backend": getattr(repository, "backend", "memory"),
        "cache_backend": getattr(repository, "cache_backend", "none"),
    }


@app.get("/api/dashboard")
def get_dashboard(learner_id: str = "demo-learner", theme_id: str = "python_foundations"):
    try:
        return repository.build_snapshot(learner_id, theme_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/themes")
def list_themes():
    return LEARNING_THEMES


@app.post("/api/recommendations/generate")
def generate_recommendations(request: GenerateRecommendationsRequest):
    try:
        return workflow_engine.run_recommendations(request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/exercises/generate")
def generate_exercise(request: GenerateExerciseRequest):
    try:
        return workflow_engine.run_exercise(request)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/exercises/{exercise_id}/submit")
def submit_exercise(exercise_id: str, request: ExerciseSubmissionRequest):
    try:
        return workflow_engine.submit_exercise(exercise_id, request.learner_id, request.theme_id, request.answers)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


async def tutor_event_stream(request: TutorAskRequest) -> AsyncIterator[str]:
    yield sse_event("status", {"message": "正在分析你的问题并检索学习资料..."})
    await asyncio.sleep(0.05)
    answer = workflow_engine.run_tutor(request)
    chunks = [segment.strip() for segment in answer.answer.split("\n\n") if segment.strip()]
    for chunk in chunks:
        yield sse_event("chunk", {"message": chunk})
        await asyncio.sleep(0.02)
    yield sse_event("final", answer.model_dump(mode="json"))


@app.post("/api/qa/ask")
async def ask_tutor(request: TutorAskRequest):
    return StreamingResponse(tutor_event_stream(request), media_type="text/event-stream")


@app.post("/api/content/upload")
def upload_content(request: ContentUploadRequest):
    try:
        return workflow_engine.run_ingestion(request)
    except ContentFetchError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
