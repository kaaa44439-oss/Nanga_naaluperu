from app.database import Base
from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime, timezone

class User(Base): #SQLAlchemy recognizes this class as a model and registers its table information in Base.metadata.
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda:datetime.now(timezone.utc))