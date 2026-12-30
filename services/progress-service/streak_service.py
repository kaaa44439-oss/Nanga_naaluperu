from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import models
from streak import calculate_streak
from sqlalchemy.orm import Session

def complete_daily_quiz(
    db: Session,
    user_id: str,
    quiz_id: str,
    timezone_name: str
):
    try:
        user_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Invalid timezone")
    completed_at = datetime.now(timezone.utc)
    today = completed_at.astimezone(user_timezone).date()

    try:
        existing_completion = db.query(
            models.DailyQuizCompletion
        ).filter(
            models.DailyQuizCompletion.user_id == user_id,
            models.DailyQuizCompletion.quiz_id == quiz_id
        ).first()

        if existing_completion:
            raise ValueError("This quiz has already been completed")
        user_streak = db.query(
            models.UserStreak
        ).filter(
            models.UserStreak.user_id == user_id
        ).first()
        if user_streak is None:
            user_streak = models.UserStreak(
                user_id=user_id,
                current_streak=1,
                last_completed_date=today
            )

            db.add(user_streak)
        else:
            updated_streak = calculate_streak(
                user_streak.last_completed_date,
                user_streak.current_streak,
                today
            )

            user_streak.current_streak = updated_streak
            user_streak.last_completed_date = today

        user_streak.longest_streak = max(
            user_streak.longest_streak or 0,
            user_streak.current_streak,
        )

        completion = models.DailyQuizCompletion(
            user_id=user_id,
            quiz_id=quiz_id,
            completed_at=completed_at.replace(tzinfo=None)
        )

        db.add(completion)
        db.commit()

        db.refresh(user_streak)
        return {
            "message": "Daily quiz completed successfully",
            "user_id": user_id,
            "quiz_id": quiz_id,
            "current_streak": user_streak.current_streak,
            "last_completed_date": str(
                user_streak.last_completed_date
            )
        }
    except Exception:
        db.rollback()
        raise
