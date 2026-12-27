from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.reminder import Reminder
from app.models.user import User
from app.schemas.reminder import ReminderCreate, ReminderResponse
from app.services.security import get_current_user

router = APIRouter(prefix="/reminders")


@router.post("/", status_code=201)
def create_reminder(
    reminder : ReminderCreate,
    user : User = Depends(get_current_user),
    db : Session = Depends(get_db)
):
    new_reminder = Reminder(
        user_id = user.id,
        remind_at = reminder.remind_at,
        message = reminder.message,
        timezone=reminder.timezone
    )

    db.add(new_reminder)
    db.commit()
    db.refresh(new_reminder)

    return {"id": new_reminder.id}


@router.get("/", response_model=list[ReminderResponse])
def get_reminders(
    user : User = Depends(get_current_user),
    db : Session = Depends(get_db)
):
    user_reminders = db.query(Reminder).filter(
        Reminder.user_id == user.id
    ).all()

    return user_reminders