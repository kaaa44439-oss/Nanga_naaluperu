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


def study_chat(
    topic: str,
    message: str,
    history: list[dict[str, str]] | None = None,
    quiz_count: int = 5,
    difficulty: str = "medium",
    match_count: int = 4,
) -> dict[str, Any]:
    chunks = retrieve_relevant_chunks(
        query=f"{topic}: {message}",
        match_count=match_count,
        filter_topic=topic,
    )
    if not chunks:
        chunks = retrieve_relevant_chunks(
            query=f"{topic}: {message}",
            match_count=match_count,
        )

    context = _format_context(chunks)

    recent_history = (history or [])[-6:]
    history_text = "\n".join(
        f"{m.get('role', 'user').upper()}: {m.get('content', '')}"
        for m in recent_history
    ) or "None (first message)"

    system_prompt = (
        "You are RecallMind's interactive study tutor. "
        "Base your teaching and quizzes strictly on the provided Reference Context. "
        "Match the user's language (English or Tamil). "
        "Always return strictly valid JSON with no extra text outside JSON."
    )

    prompt = (
        f"Topic: {topic}\n"
        f"Quiz Difficulty: {difficulty}\n"
        f"Quiz Question Count (if quiz requested): {quiz_count}\n\n"
        f"Reference Context (from uploaded document):\n{context}\n\n"
        f"Conversation History:\n{history_text}\n\n"
        f"Current User Message:\n{message}\n\n"
        "Behavior Rules:\n"
        "1. If the user wants to learn/study/understand the topic, asks a doubt, or this is the first message:\n"
        "   - Set mode to 'explain'.\n"
        "   - Give a clear, structured, easy-to-understand explanation from the Reference Context in 'reply'.\n"
        "   - Put 3 to 5 crisp bullet takeaways in 'key_points'.\n"
        "   - End 'reply' by asking if they understood and whether they want a quiz on this topic.\n"
        "   - Set 'offer_quiz' to true and 'quiz' to [].\n"
        "2. If the user asks for a quiz OR says yes/sure/ok after the assistant offered a quiz:\n"
        "   - Set mode to 'quiz'.\n"
        "   - Write a short friendly intro in 'reply'.\n"
        f"   - Generate {quiz_count} multiple-choice questions grounded in the Reference Context inside 'quiz'.\n"
        "   - Set 'offer_quiz' to false.\n\n"
        "Return JSON with exactly these keys:\n"
        '{"mode": "explain", "reply": "...", "key_points": ["..."], "offer_quiz": true, '
        '"quiz": [{"question": "...", "options": ["A", "B", "C", "D"], "correct_answer": "...", "explanation": "..."}]}'
    )

    data = _call_llm_json(prompt, system_prompt, temperature=0.3)

    if "reply" not in data:
        data = {
            "mode": "explain",
            "reply": data.get("raw_response", "Could not generate a response."),
            "key_points": [],
            "offer_quiz": True,
            "quiz": [],
        }

    return {
        "topic": topic,
        "mode": data.get("mode", "explain"),
        "reply": data.get("reply", ""),
        "key_points": data.get("key_points", []),
        "offer_quiz": bool(data.get("offer_quiz", False)),
        "quiz": data.get("quiz", []),
        "sources": [
            {"id": c.get("id"), "topic": c.get("topic"), "similarity": c.get("similarity")}
            for c in chunks
        ],
    }
