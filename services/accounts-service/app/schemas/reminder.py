from pydantic import BaseModel, ConfigDict
from datetime import datetime

class ReminderCreate(BaseModel):
    remind_at : datetime
    message : str
    timezone: str

class ReminderResponse(BaseModel):
    id : int
    remind_at : datetime
    message : str
    timezone: str

    model_config = ConfigDict(from_attributes=True)