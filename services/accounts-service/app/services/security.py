from pwdlib import PasswordHash
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from app.config import settings
from fastapi.security import OAuth2PasswordBearer
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User

password_hash = PasswordHash.recommended() # recommended is a class method that creates a PasswordHash instance with a recommended hashing algorithm.

def hash_password(password : str) -> str:
    return password_hash.hash(password)

def verify_password(password : str, hashed_password : str) -> bool:
    return password_hash.verify(password, hashed_password)

def create_access_token(user_id : int):
    current_time = datetime.now(timezone.utc)
    expiration = current_time + timedelta(minutes=60)

    payload = {
        "sub" : str(user_id),
        "exp" : expiration
    }

    token = jwt.encode(payload, settings.JWT_SECRET_KEY, "HS256")

    return token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def get_current_token(token : str = Depends(oauth2_scheme)):
    try:
        extracted_token = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        user_id = extracted_token.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Unauthorized"
            )

        return user_id

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

def get_current_user(
        id : str = Depends(get_current_token),
        db : Session = Depends(get_db)
):
    user = db.query(User).filter(User.id==int(id)).first()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="unauthorized"
        )

    return user