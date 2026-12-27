from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime

class RewardClaim(BaseModel):
    badge : str = Field(min_length=1)

class RewardResponse(BaseModel):
    id : int
    badge : str
    claimed_at : datetime

    model_config = ConfigDict(from_attributes=True)