from typing import Any
from app.config.supabase import get_supabase
from app.rag.chunker import chunk_text
from app.rag.embedder import embed_text, embed_texts


def ingest_content(
    topic: str,
    content: str,
    metadata: dict[str, Any] | None = None,
    chunk_size: int = 500,
    overlap: int = 100,
) -> dict[str, Any]:
    chunks = chunk_text(content, chunk_size=chunk_size, overlap=overlap)
    if not chunks:
        raise ValueError("No valid text chunks generated from content")

    embeddings = embed_texts(chunks)
    base_meta = metadata or {}

    rows = [
        {
            "topic": topic.strip(),
            "content": chunk,
            "metadata": {**base_meta, "chunk_index": idx},
            "embedding": vector,
        }
        for idx, (chunk, vector) in enumerate(zip(chunks, embeddings))
    ]

    supabase = get_supabase()
    result = supabase.table("content_chunks").insert(rows).execute()
    inserted = result.data or []

    return {
        "topic": topic.strip(),
        "chunks_stored": len(inserted),
        "ids": [row["id"] for row in inserted if "id" in row],
    }


def retrieve_relevant_chunks(
    query: str,
    match_count: int = 4,
    filter_topic: str | None = None,
    min_similarity: float = 0.0,
) -> list[dict[str, Any]]:
    query_embedding = embed_text(query)
    supabase = get_supabase()

    params: dict[str, Any] = {
        "query_embedding": query_embedding,
        "match_count": match_count,
        "filter_topic": filter_topic,
    }

    result = supabase.rpc("match_content_chunks", params).execute()
    rows = result.data or []

    if min_similarity > 0:
        rows = [r for r in rows if (r.get("similarity") or 0.0) >= min_similarity]

    return rows