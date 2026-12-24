from datetime import datetime, timedelta, date, time
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from spaced_repetition import calculate_sm2
from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session
from database import engine, Base, SessionLocal
import models
import schemas

Base.metadata.create_all(bind=engine)

app = FastAPI()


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
        content_id=card.content_id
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
    db.commit()
    db.refresh(card)

    return {
        "message": "Review submitted successfully",
        "card_id": card.id,
        "repetitions": card.repetitions,
        "interval": card.interval,
        "ease_factor": card.ease_factor,
        "next_review": card.next_review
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