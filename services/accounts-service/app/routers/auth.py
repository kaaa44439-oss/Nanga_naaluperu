from fastapi import APIRouter, HTTPException, Depends
from app.schemas.user import UserCreate, UserResponse, UserLogin, UserUpdate
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.services.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth")

@router.post("/registration", status_code=201, response_model=UserResponse)
def register(
    user : UserCreate,
    db : Session = Depends(get_db)
):
    user_check = db.query(User).filter(User.email==user.email).first()
    if user_check is not None:
        raise HTTPException(
            status_code=409,
            detail="Email already registered"
        )

    new_user = User(
        name = user.name,
        email = user.email,
        password = hash_password(user.password)
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


@router.post("/login")
def login(
    details : UserLogin,
    db : Session = Depends(get_db)
):
    check_user = db.query(User).filter(User.email==details.email).first()

    if check_user is None:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    if not verify_password(details.password, check_user.password):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )

    token = create_access_token(check_user.id)

    return {
        "access_token" : token,
        "token_type" : "bearer"
    }

@router.get("/me", response_model=UserResponse)
def get_user(current_user : User = Depends(get_current_user)):
    return current_user

@router.patch("/user_update", response_model=UserResponse)
def user_update(
    user_id : int,
    details : UserUpdate,
    db : Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    updated_details = details.model_dump(exclude_unset=True)

    for key , value in updated_details.items():
        if key == "password":
            setattr(user, key, hash_password(value))
        else:
            setattr(user, key, value)

    db.commit()
    db.refresh(user)

    return user