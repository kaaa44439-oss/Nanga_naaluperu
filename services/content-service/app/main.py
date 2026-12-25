import os
from typing import Any, Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.rag.retriever import ingest_content, retrieve_relevant_chunks
from app.services.agent_service import analyze_teach_back, generate_learning_content

load_dotenv(override=True)

app = FastAPI(title="RecallMind Content Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class IngestRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    metadata: dict[str, Any] | None = None
    chunk_size: int = Field(default=500, ge=100, le=2000)
    overlap: int = Field(default=100, ge=0, le=500)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    match_count: int = Field(default=4, ge=1, le=20)
    filter_topic: str | None = None
    min_similarity: float = Field(default=0.0, ge=0.0, le=1.0)


class GenerateRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    content_type: Literal["flashcards", "quiz", "summary"] = "flashcards"
    count: int = Field(default=5, ge=1, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    match_count: int = Field(default=4, ge=1, le=10)


class TeachBackRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    user_explanation: str = Field(..., min_length=1)
    match_count: int = Field(default=4, ge=1, le=10)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "content-service"}


@app.post("/ingest")
def ingest(req: IngestRequest) -> dict[str, Any]:
    try:
        return ingest_content(
            topic=req.topic,
            content=req.content,
            metadata=req.metadata,
            chunk_size=req.chunk_size,
            overlap=req.overlap,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/retrieve")
def retrieve(req: RetrieveRequest) -> dict[str, Any]:
    try:
        chunks = retrieve_relevant_chunks(
            query=req.query,
            match_count=req.match_count,
            filter_topic=req.filter_topic,
            min_similarity=req.min_similarity,
        )
        return {"count": len(chunks), "chunks": chunks}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/generate")
def generate(req: GenerateRequest) -> dict[str, Any]:
    try:
        return generate_learning_content(
            topic=req.topic,
            content_type=req.content_type,
            count=req.count,
            difficulty=req.difficulty,
            match_count=req.match_count,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/teach-back/analyze")
def teach_back(req: TeachBackRequest) -> dict[str, Any]:
    try:
        return analyze_teach_back(
            topic=req.topic,
            user_explanation=req.user_explanation,
            match_count=req.match_count,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "4002"))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=True)