import json
import re
from typing import Any
import httpx

from app.rag.retriever import retrieve_relevant_chunks
from app.services.llm_client import generate_text


def _parse_json_response(raw: str) -> dict[str, Any]:
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        brace_match = re.search(r"\{[\s\S]*\}", text)
        if brace_match:
            return json.loads(brace_match.group(0))
        return {"raw_response": raw}


def _call_llm_json(prompt: str, system_prompt: str, temperature: float = 0.3) -> dict[str, Any]:
    try:
        raw = generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            json_mode=True,
            temperature=temperature,
        )
    except httpx.HTTPStatusError as exc:
        # Some free OpenRouter endpoints reject response_format=json_object
        if exc.response.status_code == 400:
            raw = generate_text(
                prompt=prompt,
                system_prompt=system_prompt,
                json_mode=False,
                temperature=temperature,
            )
        else:
            raise

    return _parse_json_response(raw)


def _format_context(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "No stored reference chunks found. Use general accurate knowledge."
    return "\n\n".join(
        f"[Chunk {i + 1} | topic={c.get('topic', '')} | similarity={round(c.get('similarity', 0.0), 3)}]\n{c.get('content', '')}"
        for i, c in enumerate(chunks)
    )


def generate_learning_content(
    topic: str,
    content_type: str = "flashcards",
    count: int = 5,
    difficulty: str = "medium",
    match_count: int = 4,
) -> dict[str, Any]:
    chunks = retrieve_relevant_chunks(
        query=topic,
        match_count=match_count,
        filter_topic=topic,
    )
    if not chunks:
        chunks = retrieve_relevant_chunks(query=topic, match_count=match_count)

    context = _format_context(chunks)

    system_prompt = (
        "You are RecallMind's learning content engine. "
        "Always return strictly valid JSON with no extra commentary."
    )

    if content_type == "flashcards":
        schema_hint = (
            '{"topic": "...", "content_type": "flashcards", '
            '"items": [{"front": "question", "back": "concise answer", "hint": "optional hint"}]}'
        )
    elif content_type == "quiz":
        schema_hint = (
            '{"topic": "...", "content_type": "quiz", '
            '"items": [{"question": "...", "options": ["A", "B", "C", "D"], '
            '"correct_answer": "...", "explanation": "..."}]}'
        )
    else:
        schema_hint = (
            '{"topic": "...", "content_type": "summary", '
            '"summary": "...", "key_concepts": ["..."], "takeaways": ["..."]}'
        )

    prompt = (
        f"Topic: {topic}\n"
        f"Content Type: {content_type}\n"
        f"Difficulty: {difficulty}\n"
        f"Target Item Count: {count}\n\n"
        f"Reference Context:\n{context}\n\n"
        f"Generate grounded study material strictly matching this JSON structure:\n{schema_hint}"
    )

    data = _call_llm_json(prompt, system_prompt, temperature=0.3)
    return {
        "topic": topic,
        "content_type": content_type,
        "result": data,
        "sources": [
            {"id": c.get("id"), "topic": c.get("topic"), "similarity": c.get("similarity")}
            for c in chunks
        ],
    }


def analyze_teach_back(
    topic: str,
    user_explanation: str,
    match_count: int = 4,
) -> dict[str, Any]:
    chunks = retrieve_relevant_chunks(
        query=f"{topic}: {user_explanation}",
        match_count=match_count,
        filter_topic=topic,
    )
    if not chunks:
        chunks = retrieve_relevant_chunks(
            query=f"{topic}: {user_explanation}",
            match_count=match_count,
        )

    context = _format_context(chunks)

    system_prompt = (
        "You are RecallMind's Feynman teach-back evaluator. "
        "Compare the learner's explanation against the reference context and return strictly valid JSON."
    )
    prompt = (
        f"Topic: {topic}\n\n"
        f"Reference Context:\n{context}\n\n"
        f"Learner Explanation:\n{user_explanation}\n\n"
        "Return JSON with exactly these keys (score must be an integer from 0 to 100):\n"
        '{"score": 0, "strengths": ["..."], "missing_concepts": ["..."], '
        '"misconceptions": ["..."], "feedback": "...", "follow_up_question": "..."}'
    )

    analysis = _call_llm_json(prompt, system_prompt, temperature=0.2)
    if isinstance(analysis, dict) and "score" in analysis:
        try:
            analysis["score"] = max(0, min(100, int(round(float(analysis["score"])))))
        except (TypeError, ValueError):
            pass

    return {
        "topic": topic,
        "analysis": analysis,
        "sources": [
            {"id": c.get("id"), "topic": c.get("topic"), "similarity": c.get("similarity")}
            for c in chunks
        ],
    }