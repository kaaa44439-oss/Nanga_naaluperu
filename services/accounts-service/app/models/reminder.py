from app.database import Base
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime

class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    remind_at = Column(DateTime(timezone=True), nullable=False)
    timezone = Column(String, nullable=False)
    message = Column(String, nullable=False)