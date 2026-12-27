from app.database import Base
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime
from datetime import datetime, timezone
from sqlalchemy import UniqueConstraint

class Reward(Base):
    __tablename__ = "rewards"
    __table_args__ = (
        UniqueConstraint("user_id", "badge", name="unique_user_badge"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"),nullable=False)
    badge = Column(String, nullable=False)
    claimed_at = Column(DateTime(timezone=True),nullable=False, default=lambda: datetime.now(timezone.utc))