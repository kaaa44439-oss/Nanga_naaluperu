from datetime import datetime, timedelta, date, time
import os
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from spaced_repetition import calculate_sm2
from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session
from database import engine, Base, SessionLocal
import models
import schemas

Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app):
    server = None
    if os.getenv("GRPC_ENABLED", "false").lower() == "true":
        from progress_grpc_server import start_grpc
        server = start_grpc()
    try:
        yield
    finally:
        if server is not None:
            server.stop(grace=5).wait()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "progress-service"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/")
def home():
    return {"message": "RecallMind Progress Service is running"}


@app.post("/cards")
def create_card(card: schemas.CardCreate, db: Session = Depends(get_db)):

    new_card = models.Card(
    user_id=card.user_id,
    content_id=card.content_id,
    concept_id=card.concept_id
    )

    db.add(new_card)
    db.commit()
    db.refresh(new_card)

    return {
        "message": "Card created successfully",
        "card_id": new_card.id
    }
@app.get("/cards/{user_id}")
def get_cards(user_id: str, db: Session = Depends(get_db)):

    cards = db.query(models.Card).filter(
        models.Card.user_id == user_id
    ).all()

    return cards
@app.post("/cards/review")
def review_card(review: schemas.ReviewCreate, db: Session = Depends(get_db)):

    card = db.query(models.Card).filter(
        models.Card.id == review.card_id
    ).first()

    if not card:
        raise HTTPException(status_code=404, detail="Card not found")

    if review.quality < 0 or review.quality > 5:
        raise HTTPException(status_code=400, detail="Quality must be between 0 and 5")

    repetitions, interval, ease_factor = calculate_sm2(
        review.quality,
        card.repetitions,
        card.interval,
        card.ease_factor
    )

    card.repetitions = repetitions
    card.interval = interval
    card.ease_factor = ease_factor
    card.next_review = datetime.utcnow() + timedelta(days=interval)

    new_review = models.Review(
        card_id=card.id,
        quality=review.quality,
        reviewed_at=datetime.utcnow(),
        interval=interval,
        ease_factor=ease_factor
    )
    db.add(new_review)
    db.flush()

    concept_mastery = None

    if card.concept_id:
        concept = db.query(models.KnowledgeMap).filter(
            models.KnowledgeMap.user_id == card.user_id,
            models.KnowledgeMap.concept_id == card.concept_id
        ).first()

        if concept:
            concept_reviews = db.query(models.Review).join(
                models.Card,
                models.Review.card_id == models.Card.id
            ).filter(
                models.Card.user_id == card.user_id,
                models.Card.concept_id == card.concept_id
            ).all()

            average_quality = sum(
                r.quality for r in concept_reviews
            ) / len(concept_reviews)

            concept_mastery = round(
                (average_quality / 5) * 100, 2
            )

            concept.mastery_percentage = concept_mastery

    db.commit()
    db.refresh(card)

    return {
        "message": "Review submitted successfully",
        "card_id": card.id,
        "repetitions": card.repetitions,
        "interval": card.interval,
        "ease_factor": card.ease_factor,
        "next_review": card.next_review,
        "concept_mastery_percentage": concept_mastery
    }
@app.get("/reviews/{card_id}")
def get_review_history(card_id: int, db: Session = Depends(get_db)):

    reviews = db.query(models.Review).filter(
        models.Review.card_id == card_id
    ).all()

    return reviews
@app.get("/cards/due/{user_id}")
def get_due_cards(user_id: str, db: Session = Depends(get_db)):

    current_time = datetime.utcnow()

    due_cards = db.query(models.Card).filter(
        models.Card.user_id == user_id,
        models.Card.next_review <= current_time
    ).all()

    return due_cards
@app.get("/stats/{user_id}")
def get_study_statistics(user_id: str, db: Session = Depends(get_db)):

    total_cards = db.query(models.Card).filter(
        models.Card.user_id == user_id
    ).count()

    reviewed_cards = db.query(models.Card).filter(
        models.Card.user_id == user_id,
        models.Card.repetitions > 0
    ).count()

    pending_cards = total_cards - reviewed_cards

    total_reviews = db.query(models.Review).join(
        models.Card
    ).filter(
        models.Card.user_id == user_id
    ).count()

    return {
        "user_id": user_id,
        "total_cards": total_cards,
        "reviewed_cards": reviewed_cards,
        "pending_cards": pending_cards,
        "total_reviews": total_reviews
    }
@app.get("/streak/{user_id}")
def get_user_streak(user_id: str, db: Session = Depends(get_db)):

    user_streak = db.query(models.UserStreak).filter(
        models.UserStreak.user_id == user_id
    ).first()

    if user_streak is None:
        raise HTTPException(
            status_code=404,
            detail="Streak not found for this user"
        )
    return {
        "user_id": user_streak.user_id,
        "current_streak": user_streak.current_streak,
        "longest_streak": user_streak.longest_streak,
        "last_completed_date": str(user_streak.last_completed_date)
    }
@app.get("/quiz-history/{user_id}")
def get_quiz_history(user_id: str, db: Session = Depends(get_db)):

    history = db.query(models.DailyQuizCompletion).filter(
        models.DailyQuizCompletion.user_id == user_id
    ).order_by(
        models.DailyQuizCompletion.completed_at.desc()
    ).all()

    return [
        {
            "quiz_id": item.quiz_id,
            "completed_at": item.completed_at
        }
        for item in history
    ]
@app.get("/daily-quiz-count/{user_id}")
def get_daily_quiz_count(
    user_id: str,
    target_date: date,
    timezone: str,
    db: Session = Depends(get_db)
):
    from zoneinfo import ZoneInfo

    try:
        user_timezone = ZoneInfo(timezone)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid timezone"
        )

    start_time = datetime.combine(
        target_date,
        datetime.min.time(),
        tzinfo=user_timezone
    )

    end_time = datetime.combine(
        target_date + timedelta(days=1),
        datetime.min.time(),
        tzinfo=user_timezone
    )

    start_utc = start_time.astimezone(
        ZoneInfo("UTC")
    ).replace(tzinfo=None)

    end_utc = end_time.astimezone(
        ZoneInfo("UTC")
    ).replace(tzinfo=None)

    total = db.query(models.DailyQuizCompletion).filter(
        models.DailyQuizCompletion.user_id == user_id,
        models.DailyQuizCompletion.completed_at >= start_utc,
        models.DailyQuizCompletion.completed_at < end_utc
    ).count()

    return {
        "user_id": user_id,
        "date": str(target_date),
        "total_quizzes_completed": total
    }
@app.get("/weekly-quiz-stats/{user_id}")
def get_weekly_quiz_stats(
    user_id: str,
    timezone: str,
    db: Session = Depends(get_db)
):
    try:
        user_timezone = ZoneInfo(timezone)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid timezone"
        )

    today = datetime.now(user_timezone).date()

    weekly_stats = []

    for i in range(6, -1, -1):

        target_date = today - timedelta(days=i)

        start_time = datetime.combine(
            target_date,
            time.min,
            tzinfo=user_timezone
        )

        end_time = datetime.combine(
            target_date + timedelta(days=1),
            time.min,
            tzinfo=user_timezone
        )

        start_utc = start_time.astimezone(
            ZoneInfo("UTC")
        ).replace(tzinfo=None)

        end_utc = end_time.astimezone(
            ZoneInfo("UTC")
        ).replace(tzinfo=None)

        total = db.query(
            models.DailyQuizCompletion
        ).filter(
            models.DailyQuizCompletion.user_id == user_id,
            models.DailyQuizCompletion.completed_at >= start_utc,
            models.DailyQuizCompletion.completed_at < end_utc
        ).count()

        weekly_stats.append({
            "date": str(target_date),
            "total_quizzes_completed": total
        })

    return {
        "user_id": user_id,
        "weekly_statistics": weekly_stats
    }
@app.get("/monthly-stats/{user_id}")
def get_monthly_stats(
    user_id: str,
    timezone: str,
    db: Session = Depends(get_db)
):
    try:
        user_timezone = ZoneInfo(timezone)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid timezone"
        )

    today = datetime.now(user_timezone).date()

    month_start = today.replace(day=1)

    if today.month == 12:
        next_month = date(today.year + 1, 1, 1)
    else:
        next_month = date(today.year, today.month + 1, 1)

    start_time = datetime.combine(
        month_start, time.min, tzinfo=user_timezone
    )

    end_time = datetime.combine(
        next_month, time.min, tzinfo=user_timezone
    )

    start_utc = start_time.astimezone(
        ZoneInfo("UTC")
    ).replace(tzinfo=None)

    end_utc = end_time.astimezone(
        ZoneInfo("UTC")
    ).replace(tzinfo=None)

    total_quizzes = db.query(
        models.DailyQuizCompletion
    ).filter(
        models.DailyQuizCompletion.user_id == user_id,
        models.DailyQuizCompletion.completed_at >= start_utc,
        models.DailyQuizCompletion.completed_at < end_utc
    ).count()

    total_reviews = db.query(
        models.Review
    ).join(
        models.Card
    ).filter(
        models.Card.user_id == user_id,
        models.Review.reviewed_at >= start_utc,
        models.Review.reviewed_at < end_utc
    ).count()

    return {
        "user_id": user_id,
        "month": today.strftime("%B"),
        "year": today.year,
        "total_quizzes_completed": total_quizzes,
        "total_flashcard_reviews": total_reviews
    }

@app.post("/study/start/{user_id}")
def start_study_session(user_id: str, db: Session = Depends(get_db)):
    session = models.StudySession(
        user_id=user_id,
        started_at=datetime.utcnow()
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "message": "Study session started",
        "session_id": session.id,
        "started_at": session.started_at
    }


@app.put("/study/end/{session_id}")
def end_study_session(session_id: int, db: Session = Depends(get_db)):
    session = db.query(models.StudySession).filter(
        models.StudySession.id == session_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Study session not found")

    if session.ended_at is not None:
        raise HTTPException(status_code=400, detail="Study session already ended")

    session.ended_at = datetime.utcnow()

    duration = session.ended_at - session.started_at
    session.duration_minutes = int(duration.total_seconds() / 60)

    db.commit()
    db.refresh(session)

    return {
        "message": "Study session completed",
        "session_id": session.id,
        "duration_minutes": session.duration_minutes
    }


@app.get("/study/history/{user_id}")
def get_study_history(user_id: str, db: Session = Depends(get_db)):
    sessions = db.query(models.StudySession).filter(
        models.StudySession.user_id == user_id
    ).order_by(models.StudySession.started_at.desc()).all()

    return sessions


@app.get("/study/total/{user_id}")
def get_total_study_time(user_id: str, db: Session = Depends(get_db)):
    sessions = db.query(models.StudySession).filter(
        models.StudySession.user_id == user_id,
        models.StudySession.ended_at.isnot(None)
    ).all()

    total_minutes = sum(session.duration_minutes for session in sessions)

    return {
        "user_id": user_id,
        "total_sessions": len(sessions),
        "total_minutes": total_minutes,
        "total_hours": round(total_minutes / 60, 2)
    }
@app.put("/goals/{user_id}")
def set_daily_goal(
    user_id: str,
    target_minutes: int,
    db: Session = Depends(get_db)
):
    if target_minutes <= 0:
        raise HTTPException(
            status_code=400,
            detail="Target minutes must be greater than zero"
        )

    goal = db.query(models.DailyGoal).filter(
        models.DailyGoal.user_id == user_id
    ).first()

    if goal:
        goal.target_minutes = target_minutes
    else:
        goal = models.DailyGoal(
            user_id=user_id,
            target_minutes=target_minutes
        )
        db.add(goal)

    db.commit()
    db.refresh(goal)

    return {
        "message": "Daily goal saved successfully",
        "user_id": user_id,
        "target_minutes": goal.target_minutes
    }


@app.get("/goals/{user_id}")
def get_daily_goal(
    user_id: str,
    db: Session = Depends(get_db)
):
    goal = db.query(models.DailyGoal).filter(
        models.DailyGoal.user_id == user_id
    ).first()

    if not goal:
        raise HTTPException(
            status_code=404,
            detail="Daily goal not found. Set a goal first."
        )

    today = date.today()

    sessions = db.query(models.StudySession).filter(
        models.StudySession.user_id == user_id,
        models.StudySession.ended_at.isnot(None),
        models.StudySession.started_at >= datetime.combine(today, time.min),
        models.StudySession.started_at < datetime.combine(
            today + timedelta(days=1), time.min
        )
    ).all()

    completed_minutes = sum(
        session.duration_minutes for session in sessions
    )

    percentage = round(
        (completed_minutes / goal.target_minutes) * 100, 2
    )

    return {
        "user_id": user_id,
        "date": today,
        "target_minutes": goal.target_minutes,
        "completed_minutes": completed_minutes,
        "remaining_minutes": max(
            goal.target_minutes - completed_minutes, 0
        ),
        "progress_percentage": min(percentage, 100),
        "goal_completed": completed_minutes >= goal.target_minutes
    }
@app.get("/remedial-cards/{user_id}")
def get_remedial_cards(user_id: str, db: Session = Depends(get_db)):

    cards = db.query(models.Card).filter(
        models.Card.user_id == user_id
    ).all()

    weak_concepts = db.query(models.KnowledgeMap).filter(
        models.KnowledgeMap.user_id == user_id,
        models.KnowledgeMap.mastery_percentage < 60
    ).all()

    weak_concept_map = {
        concept.concept_id: concept
        for concept in weak_concepts
    }

    remedial_cards = []

    for card in cards:
        failed_reviews = db.query(models.Review).filter(
            models.Review.card_id == card.id,
            models.Review.quality < 3
        ).count()

        concept = weak_concept_map.get(card.concept_id)

        if failed_reviews >= 2 or concept:
            remedial_cards.append({
                "card_id": card.id,
                "content_id": card.content_id,
                "concept_id": card.concept_id,
                "concept_name": concept.concept_name if concept else None,
                "mastery_percentage": concept.mastery_percentage if concept else None,
                "failed_reviews": failed_reviews,
                "recommendation_reason": (
                    "Weak topic" if concept and failed_reviews < 2
                    else "Repeated failed reviews" if not concept
                    else "Weak topic and repeated failed reviews"
                ),
                "message": "This card is recommended for additional practice"
            })

    return {
        "user_id": user_id,
        "remedial_cards": remedial_cards,
        "total_remedial_cards": len(remedial_cards)
    }

@app.get("/mastery/{user_id}")
def get_mastery_insights(user_id: str, db: Session = Depends(get_db)):

    cards = db.query(models.Card).filter(
        models.Card.user_id == user_id
    ).all()

    total_quality = 0
    total_reviews = 0
    weak_cards = []
    card_results = []

    for card in cards:
        reviews = db.query(models.Review).filter(
            models.Review.card_id == card.id
        ).all()

        if not reviews:
            continue

        average_quality = sum(r.quality for r in reviews) / len(reviews)
        mastery = round((average_quality / 5) * 100, 2)

        total_quality += sum(r.quality for r in reviews)
        total_reviews += len(reviews)

        result = {
            "card_id": card.id,
            "content_id": card.content_id,
            "mastery_percentage": mastery
        }

        card_results.append(result)

        if average_quality < 3:
            weak_cards.append(result)

    overall_mastery = (
        round((total_quality / (total_reviews * 5)) * 100, 2)
        if total_reviews > 0 else 0
    )

    return {
        "user_id": user_id,
        "overall_mastery_percentage": overall_mastery,
        "total_reviewed_cards": len(card_results),
        "weak_cards": weak_cards,
        "total_weak_cards": len(weak_cards),
        "card_mastery": card_results
    }
@app.post("/knowledge-map/{user_id}")
def add_knowledge_concept(
    user_id: str,
    concept_id: str,
    concept_name: str,
    parent_concept_id: str = None,
    db: Session = Depends(get_db)
):
    concept = db.query(models.KnowledgeMap).filter(
        models.KnowledgeMap.user_id == user_id,
        models.KnowledgeMap.concept_id == concept_id
    ).first()

    if concept:
        raise HTTPException(status_code=400, detail="Concept already exists")

    new_concept = models.KnowledgeMap(
        user_id=user_id,
        concept_id=concept_id,
        concept_name=concept_name,
        parent_concept_id=parent_concept_id,
        mastery_percentage=0
    )

    db.add(new_concept)
    db.commit()
    db.refresh(new_concept)

    return new_concept


@app.get("/knowledge-map/{user_id}")
def get_knowledge_map(user_id: str, db: Session = Depends(get_db)):
    concepts = db.query(models.KnowledgeMap).filter(
        models.KnowledgeMap.user_id == user_id
    ).all()

    return {
        "user_id": user_id,
        "total_concepts": len(concepts),
        "concepts": concepts
    }
@app.put("/knowledge-map/{user_id}/{concept_id}")
def update_concept_mastery(
    user_id: str,
    concept_id: str,
    mastery_percentage: float,
    db: Session = Depends(get_db)
):
    if mastery_percentage < 0 or mastery_percentage > 100:
        raise HTTPException(
            status_code=400,
            detail="Mastery must be between 0 and 100"
        )

    concept = db.query(models.KnowledgeMap).filter(
        models.KnowledgeMap.user_id == user_id,
        models.KnowledgeMap.concept_id == concept_id
    ).first()

    if not concept:
        raise HTTPException(status_code=404, detail="Concept not found")

    concept.mastery_percentage = mastery_percentage

    db.commit()
    db.refresh(concept)

    return {
        "message": "Concept mastery updated",
        "concept_id": concept_id,
        "mastery_percentage": concept.mastery_percentage
    }
@app.get("/weak-topics/{user_id}")
def get_weak_topics(
    user_id: str,
    db: Session = Depends(get_db)
):
    concepts = db.query(models.KnowledgeMap).filter(
        models.KnowledgeMap.user_id == user_id
    ).all()

    weak_topics = []

    for concept in concepts:
        if concept.mastery_percentage < 60:
            weak_topics.append({
                "concept_id": concept.concept_id,
                "concept_name": concept.concept_name,
                "mastery_percentage": concept.mastery_percentage,
                "parent_concept_id": concept.parent_concept_id
            })

    return {
        "user_id": user_id,
        "weak_topic_threshold": 60,
        "total_weak_topics": len(weak_topics),
        "weak_topics": weak_topics
    }
