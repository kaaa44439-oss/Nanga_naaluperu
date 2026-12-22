from pydantic import BaseModel, EmailStr, Field, ConfigDict
from datetime import datetime
from typing import Optional

class UserCreate(BaseModel):
    name : str
    email : EmailStr
    password : str = Field(min_length = 8)

class UserLogin(BaseModel):
    email : EmailStr
    password : str

class UserResponse(BaseModel):
    id : int
    name : str
    email : str
    created_at : datetime
    model_config = ConfigDict(from_attributes=True)

class UserUpdate(BaseModel):
    name : str | None = None
    email : EmailStr | None = None
    password : str | None = Field(default = None, min_length = 8)