from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, UniqueConstraint, Date
from database import Base

class Card(Base):
    __tablename__ = "cards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False)
    content_id = Column(String, nullable=False)
    concept_id = Column(String, nullable=True)
    next_review = Column(DateTime, nullable=True)
    interval = Column(Integer, default=0)
    ease_factor = Column(Float, default=2.5)
    repetitions = Column(Integer, default=0)
class Review(Base):
    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    card_id = Column(Integer, ForeignKey("cards.id"), nullable=False)
    quality = Column(Integer, nullable=False)
    reviewed_at = Column(DateTime, nullable=False)
    interval = Column(Integer, nullable=False)
    ease_factor = Column(Float, nullable=False)
class DailyQuizCompletion(Base):
    __tablename__ = "daily_quiz_completions"
    __table_args__ = (
    UniqueConstraint("user_id", "quiz_id", name="unique_user_quiz"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False)
    quiz_id = Column(String, nullable=False)
    completed_at = Column(DateTime, nullable=False)
class UserStreak(Base):
    __tablename__ = "user_streaks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False, unique=True)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    last_completed_date = Column(Date, nullable=True)
class StudySession(Base):
    __tablename__ = "study_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False)
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, default=0)
class DailyGoal(Base):
    __tablename__ = "daily_goals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False, unique=True)
    target_minutes = Column(Integer, nullable=False, default=60)

class KnowledgeMap(Base):
    __tablename__ = "knowledge_map"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, nullable=False)
    concept_id = Column(String, nullable=False)
    concept_name = Column(String, nullable=False)
    mastery_percentage = Column(Float, default=0)
    parent_concept_id = Column(String, nullable=True)
