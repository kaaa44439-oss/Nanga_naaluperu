from pydantic import BaseModel


class CardCreate(BaseModel):
    user_id: str
    content_id: str
    concept_id: str | None = None


class ReviewCreate(BaseModel):
    card_id: int
    quality: int