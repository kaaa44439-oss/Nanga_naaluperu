import base64
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "your", "make",
    "create", "give", "about", "have", "will", "what", "when", "where", "which",
    "plan", "quiz", "cards", "flashcards", "summary", "roadmap", "questions", "day",
}

_fallback_ids = {"learning_sets": 100, "teach_back_sessions": 50}


class GenerateBody(BaseModel):
    sourceText: Optional[str] = None
    instructions: Optional[str] = None
    dailyMinutes: Optional[int] = None


class TeachBackBody(BaseModel):
    topic: Optional[str] = None
    transcript: Optional[str] = None


# ---------- 1. Trust API Gateway (JWT is verified by API Gateway) ----------
def _extract_user_id_from_jwt_payload(auth_header: Optional[str]) -> Optional[int]:
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    parts = auth_header[7:].strip().split(".")
    if len(parts) != 3:
        return None
    try:
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding))
        raw_id = payload.get("userId") or payload.get("user_id") or payload.get("id") or payload.get("sub")
        user_id = int(raw_id)
        return user_id if user_id > 0 else None
    except Exception:
        return None


def get_gateway_user(
    request: Request,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> Dict[str, Any]:
    candidate = (
        x_user_id
        or request.headers.get("x-auth-user-id")
        or request.headers.get("x-userid")
        or request.headers.get("user-id")
    )
    if candidate:
        try:
            uid = int(str(candidate).strip())
            if uid > 0:
                return {"id": uid}
        except ValueError:
            pass

    token_uid = _extract_user_id_from_jwt_payload(request.headers.get("authorization"))
    if token_uid:
        return {"id": token_uid}

    return {"id": 1}


# ---------- 2. RAG Splitting (<= 850 chars) & Top-12 Retrieval ----------
def split_into_passages(text: str, max_len: int = 850) -> List[Dict[str, Any]]:
    cleaned = text.replace("\r\n", "\n").strip()
    if not cleaned:
        return []

    sentences = [s.strip() for s in re.split(r"(?<=[.?!])\s+|\n{2,}", cleaned) if s.strip()]
    passages: List[str] = []
    current = ""

    for s in sentences:
        if len(s) > max_len:
            if current:
                passages.append(current.strip())
                current = ""
            start = 0
            while start < len(s):
                end = min(start + max_len, len(s))
                if end < len(s):
                    last_space = s.rfind(" ", start, end)
                    if last_space > start + max_len // 2:
                        end = last_space
                chunk = s[start:end].strip()
                if chunk:
                    passages.append(chunk)
                start = end
            continue

        if current and (len(current) + 1 + len(s)) > max_len:
            passages.append(current.strip())
            current = s
        else:
            current = f"{current} {s}" if current else s

    if current.strip():
        passages.append(current.strip())

    return [{"number": i + 1, "text": p} for i, p in enumerate(passages)]


def _tokenize(text: str) -> List[str]:
    words = re.sub(r"[^a-z0-9\s]", " ", text.lower()).split()
    return [w for w in words if len(w) >= 3 and w not in STOPWORDS]


def retrieve_top_passages(
    passages: List[Dict[str, Any]], instructions: str, top_k: int = 12
) -> List[Dict[str, Any]]:
    if len(passages) <= top_k:
        return passages

    query_terms = set(_tokenize(instructions))
    if not query_terms:
        step = len(passages) / top_k
        return [passages[int(i * step)] for i in range(top_k)]

    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for idx, p in enumerate(passages):
        words = _tokenize(p["text"])
        word_set = set(words)
        score = sum(2.0 for t in query_terms if t in word_set)
        score += sum(0.2 for w in words if w in query_terms)
        scored.append((score, idx, p))

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = [item[2] for item in scored[:top_k]]
    top.sort(key=lambda p: p["number"])
    return top


# ---------- 3. Existing OpenRouter LLM Caller ----------
async def call_openrouter_json(prompt: str) -> Optional[Dict[str, Any]]:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=502, detail="OPENROUTER_API_KEY is not configured in .env")

    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    model = (
        os.getenv("OPENROUTER_MODEL")
        or os.getenv("OPENROUTER_CHAT_MODEL")
        or os.getenv("LLM_MODEL")
        or "openai/gpt-4o-mini"
    ).strip()

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            res = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,
                },
            )
    except Exception:
        raise HTTPException(status_code=502, detail="Failed to reach OpenRouter API")

    if res.status_code != 200:
        detail = f"OpenRouter API error (HTTP {res.status_code})"
        try:
            err_msg = res.json().get("error", {}).get("message")
            if err_msg:
                detail = f"OpenRouter API error ({res.status_code}): {err_msg}"
        except Exception:
            pass
        raise HTTPException(status_code=502, detail=detail)

    try:
        raw_text = res.json()["choices"][0]["message"]["content"]
    except Exception:
        raise HTTPException(status_code=502, detail="OpenRouter returned empty content")

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


# ---------- 4. Strict Validation Rules ----------
def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _is_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def extract_daily_budget(instructions: str, explicit_budget: Any = None) -> Optional[float]:
    if _is_number(explicit_budget) and explicit_budget > 0:
        return float(explicit_budget)
    m = re.search(
        r"(\d+)\s*(?:min|mins|minutes)\s*(?:per|a|/)?\s*day|(\d+)\s*(?:min|mins|minutes)\s*daily",
        instructions or "",
        re.IGNORECASE,
    )
    if m:
        val = int(m.group(1) or m.group(2))
        if val > 0:
            return float(val)
    return None


def validate_generated_content(
    obj: Optional[Dict[str, Any]], valid_nums: List[int], daily_budget: Optional[float]
) -> List[str]:
    errors: List[str] = []
    valid_set = set(valid_nums)

    if not isinstance(obj, dict):
        return ["Response must be a JSON object"]

    if not _is_non_empty_str(obj.get("title")) or len(obj["title"]) >= 12000:
        errors.append("title must be non-empty and under 12,000 characters")

    for field in ("summary", "plan", "quiz", "cards", "roadmap"):
        val = obj.get(field)
        if not isinstance(val, list):
            errors.append(f"{field} must be an array")
        elif len(val) > 80:
            errors.append(f"{field} must have at most 80 items")

    if errors:
        return errors

    for i, item in enumerate(obj["summary"]):
        if not isinstance(item, dict):
            errors.append(f"summary[{i}] must be an object")
            continue
        if not _is_non_empty_str(item.get("title")):
            errors.append(f"summary[{i}].title must be non-empty")
        if not _is_non_empty_str(item.get("text")):
            errors.append(f"summary[{i}].text must be non-empty")
        if not _is_int(item.get("source")) or item["source"] not in valid_set:
            errors.append(f"summary[{i}].source invalid")

    for i, item in enumerate(obj["plan"]):
        if not isinstance(item, dict):
            errors.append(f"plan[{i}] must be an object")
            continue
        if not _is_int(item.get("day")) or item["day"] != i + 1:
            errors.append(f"plan[{i}].day must be {i + 1}")
        if not _is_non_empty_str(item.get("title")):
            errors.append(f"plan[{i}].title must be non-empty")
        mins = item.get("minutes")
        if not _is_number(mins) or mins <= 0:
            errors.append(f"plan[{i}].minutes must be positive")
        elif daily_budget is not None and mins > daily_budget:
            errors.append(f"plan[{i}].minutes exceeds daily budget ({daily_budget})")
        tasks = item.get("tasks")
        if not isinstance(tasks, list) or not tasks or not all(_is_non_empty_str(t) for t in tasks):
            errors.append(f"plan[{i}].tasks must be non-empty strings")
        sources = item.get("sources")
        if not isinstance(sources, list) or not sources or not all(_is_int(s) and s in valid_set for s in sources):
            errors.append(f"plan[{i}].sources invalid")

    for i, item in enumerate(obj["quiz"]):
        if not isinstance(item, dict):
            errors.append(f"quiz[{i}] must be an object")
            continue
        if not _is_non_empty_str(item.get("question")):
            errors.append(f"quiz[{i}].question must be non-empty")
        opts = item.get("options")
        if not isinstance(opts, list) or len(opts) != 4 or not all(_is_non_empty_str(o) for o in opts):
            errors.append(f"quiz[{i}].options must have exactly 4 non-empty strings")
        elif len({o.strip().lower() for o in opts}) != 4:
            errors.append(f"quiz[{i}].options must be 4 distinct strings")
        if not _is_int(item.get("correct")) or not (0 <= item["correct"] <= 3):
            errors.append(f"quiz[{i}].correct must be integer 0-3")
        if not _is_non_empty_str(item.get("explanation")):
            errors.append(f"quiz[{i}].explanation must be non-empty")
        if not _is_int(item.get("source")) or item["source"] not in valid_set:
            errors.append(f"quiz[{i}].source invalid")

    concepts = set()
    for i, item in enumerate(obj["cards"]):
        if not isinstance(item, dict):
            errors.append(f"cards[{i}] must be an object")
            continue
        c = item.get("concept")
        if not _is_non_empty_str(c):
            errors.append(f"cards[{i}].concept must be non-empty")
        else:
            key = c.strip().lower()
            if key in concepts:
                errors.append(f"cards[{i}].concept duplicated")
            concepts.add(key)
        if not _is_non_empty_str(item.get("question")):
            errors.append(f"cards[{i}].question must be non-empty")
        if not _is_non_empty_str(item.get("answer")):
            errors.append(f"cards[{i}].answer must be non-empty")
        if not _is_int(item.get("source")) or item["source"] not in valid_set:
            errors.append(f"cards[{i}].source invalid")
        if not isinstance(item.get("prerequisites"), list):
            errors.append(f"cards[{i}].prerequisites must be an array")

    for i, item in enumerate(obj["cards"]):
        if not isinstance(item, dict) or not isinstance(item.get("prerequisites"), list) or not _is_non_empty_str(item.get("concept")):
            continue
        self_key = item["concept"].strip().lower()
        for prereq in item["prerequisites"]:
            if not _is_non_empty_str(prereq):
                errors.append(f"cards[{i}].prerequisites invalid item")
                continue
            p_key = prereq.strip().lower()
            if p_key == self_key or p_key not in concepts:
                errors.append(f"cards[{i}].prerequisites invalid reference '{prereq}'")

    topics = set()
    for i, item in enumerate(obj["roadmap"]):
        if not isinstance(item, dict):
            errors.append(f"roadmap[{i}] must be an object")
            continue
        t = item.get("topic")
        if not _is_non_empty_str(t):
            errors.append(f"roadmap[{i}].topic must be non-empty")
        else:
            topics.add(t.strip().lower())
        if not isinstance(item.get("dependsOn"), list):
            errors.append(f"roadmap[{i}].dependsOn must be an array")
        if not _is_int(item.get("source")) or item["source"] not in valid_set:
            errors.append(f"roadmap[{i}].source invalid")

    for i, item in enumerate(obj["roadmap"]):
        if not isinstance(item, dict) or not isinstance(item.get("dependsOn"), list) or not _is_non_empty_str(item.get("topic")):
            continue
        self_t = item["topic"].strip().lower()
        for dep in item["dependsOn"]:
            if not _is_non_empty_str(dep):
                errors.append(f"roadmap[{i}].dependsOn invalid item")
                continue
            d_key = dep.strip().lower()
            if d_key == self_t or d_key not in topics:
                errors.append(f"roadmap[{i}].dependsOn invalid reference '{dep}'")

    return errors


def validate_teach_back(obj: Optional[Dict[str, Any]]) -> List[str]:
    if not isinstance(obj, dict):
        return ["Response must be a JSON object"]
    errors: List[str] = []
    score = obj.get("masteryScore")
    if not _is_number(score) or not (0 <= score <= 100):
        errors.append("masteryScore must be a number 0-100")
    mistakes = obj.get("mistakes")
    if not isinstance(mistakes, list) or not all(_is_non_empty_str(m) for m in mistakes):
        errors.append("mistakes must be an array of non-empty strings")
    return errors


# ---------- 5. Optional Supabase Persistence ----------
def _save_to_supabase(table: str, row: Dict[str, Any]) -> int:
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY") or "").strip()
    if url and key:
        try:
            from supabase import create_client
            sb = create_client(url, key)
            res = sb.table(table).insert(row).execute()
            if res.data and isinstance(res.data, list) and "id" in res.data[0]:
                return int(res.data[0]["id"])
        except Exception as exc:
            print(f"[warn] Supabase insert into {table} skipped: {exc}")

    _fallback_ids[table] += 1
    return _fallback_ids[table]


# ---------- 6. Endpoints (Gateway Auth + OpenRouter + Swagger Request Body) ----------
@router.post("/generate")
async def generate_learning_set(
    body: GenerateBody = Body(
        ...,
        example={
            "sourceText": "Mitochondria are double-membrane organelles found in most eukaryotic cells. They generate most of the cell's supply of adenosine triphosphate (ATP), used as a source of chemical energy, through cellular respiration including glycolysis, the Krebs cycle, and the electron transport chain. Mitochondria also contain their own circular DNA and ribosomes, supporting the endosymbiotic theory.",
            "instructions": "Make a 2-day plan, 2 quiz questions, 2 flashcards, and a roadmap.",
            "dailyMinutes": 30,
        },
    ),
    user: Dict[str, Any] = Depends(get_gateway_user),
):
    source_text = body.sourceText
    instructions = body.instructions
    daily_minutes = body.dailyMinutes

    if not _is_non_empty_str(source_text):
        raise HTTPException(status_code=400, detail="sourceText is required")
    if len(source_text) > 60000:
        raise HTTPException(status_code=400, detail="sourceText exceeds 60,000 characters")
    word_count = len(source_text.strip().split())
    if word_count < 35:
        raise HTTPException(status_code=400, detail=f"sourceText must be at least 35 words (got {word_count})")
    if not _is_non_empty_str(instructions):
        raise HTTPException(status_code=400, detail="instructions is required")

    all_passages = split_into_passages(source_text, 850)
    selected = retrieve_top_passages(all_passages, instructions, 12)
    valid_nums = [p["number"] for p in selected]
    budget = extract_daily_budget(instructions, daily_minutes)

    passage_block = "\n\n".join(f"[Passage {p['number']}]\n{p['text']}" for p in selected)
    nums_str = ", ".join(str(n) for n in valid_nums)
    budget_rule = f"Each day's minutes MUST be <= {int(budget)}." if budget else "Each day must have positive integer minutes."

    parsed = None
    errors: List[str] = []

    for attempt in (1, 2):
        retry_note = ""
        if attempt == 2 and errors:
            retry_note = "\nFIX THESE VALIDATION ERRORS FROM YOUR PREVIOUS ATTEMPT:\n- " + "\n- ".join(errors) + "\n"

        prompt = f"""You are an educational content generator.
Generate a structured study set grounded ONLY in the numbered passages below.

INSTRUCTIONS: {instructions}

PASSAGES (ONLY valid source numbers: [{nums_str}]):
{passage_block}
{retry_note}
RULES:
1. Return ONLY valid JSON matching the schema below. No markdown, no extra text.
2. Every "source" and "sources" number MUST be one of [{nums_str}].
3. "plan" days must be consecutive integers starting at 1. {budget_rule}
4. Every "quiz" item must have EXACTLY 4 distinct options and integer "correct" in 0..3.
5. "cards" concepts must be unique; "prerequisites" can only reference other card concepts in this response (never itself).
6. "roadmap" "dependsOn" can only reference other roadmap topics in this response (never itself).
7. Every array has at most 80 items.

SCHEMA:
{{
  "title": "string",
  "summary": [{{"title": "string", "text": "string", "source": {valid_nums[0]}}}],
  "plan": [{{"day": 1, "title": "string", "minutes": 20, "tasks": ["string"], "sources": [{valid_nums[0]}]}}],
  "quiz": [{{"question": "string", "options": ["A", "B", "C", "D"], "correct": 0, "explanation": "string", "source": {valid_nums[0]}}}],
  "cards": [{{"concept": "string", "question": "string", "answer": "string", "source": {valid_nums[0]}, "prerequisites": []}}],
  "roadmap": [{{"topic": "string", "dependsOn": [], "source": {valid_nums[0]}}}]
}}"""

        parsed = await call_openrouter_json(prompt)
        errors = validate_generated_content(parsed, valid_nums, budget)
        if not errors:
            break

    if errors or not parsed:
        raise HTTPException(status_code=422, detail={"error": "AI response failed validation", "details": errors})

    content_json = {
        "summary": parsed["summary"],
        "plan": parsed["plan"],
        "quiz": parsed["quiz"],
        "cards": parsed["cards"],
        "roadmap": parsed["roadmap"],
        "extras": {},
    }
    record_id = _save_to_supabase(
        "learning_sets",
        {"user_id": user["id"], "title": parsed["title"].strip(), "content": content_json},
    )

    return {
        "id": record_id,
        "title": parsed["title"].strip(),
        "summary": parsed["summary"],
        "plan": parsed["plan"],
        "quiz": parsed["quiz"],
        "cards": parsed["cards"],
        "roadmap": parsed["roadmap"],
    }


@router.post("/teach-back/analyze")
async def analyze_teach_back(
    body: TeachBackBody = Body(
        ...,
        example={
            "topic": "Mitochondria function",
            "transcript": "Mitochondria break down sugar to make ATP and have their own DNA.",
        },
    ),
    user: Dict[str, Any] = Depends(get_gateway_user),
):
    topic = body.topic
    transcript = body.transcript

    if not _is_non_empty_str(topic):
        raise HTTPException(status_code=400, detail="topic is required")
    if not _is_non_empty_str(transcript):
        raise HTTPException(status_code=400, detail="transcript is required")

    parsed = None
    errors: List[str] = []

    for attempt in (1, 2):
        retry_note = ""
        if attempt == 2 and errors:
            retry_note = "\nFIX THESE ERRORS:\n- " + "\n- ".join(errors) + "\n"

        prompt = f"""Evaluate this student's teach-back explanation and return ONLY valid JSON.

TOPIC: {topic.strip()}
TRANSCRIPT:
\"\"\"{transcript.strip()}\"\"\"
{retry_note}
Return exact JSON schema (no markdown):
{{
  "masteryScore": 72,
  "mistakes": ["Specific mistake or missing concept 1", "Specific mistake 2"]
}}"""

        parsed = await call_openrouter_json(prompt)
        errors = validate_teach_back(parsed)
        if not errors:
            break

    if errors or not parsed:
        raise HTTPException(status_code=422, detail={"error": "AI response failed validation", "details": errors})

    score = int(round(parsed["masteryScore"]))
    mistakes = [m.strip() for m in parsed["mistakes"]]

    session_id = _save_to_supabase(
        "teach_back_sessions",
        {"user_id": user["id"], "topic": topic.strip(), "mastery_score": score, "mistakes": mistakes},
    )

    return {
        "sessionId": session_id,
        "masteryScore": score,
        "mistakes": mistakes,
    }