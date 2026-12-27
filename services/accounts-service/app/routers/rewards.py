from fastapi import APIRouter, Depends, HTTPException
from app.models.user import User
from app.models.reward import Reward
from app.services.security import get_current_user
from app.schemas.reward import RewardClaim, RewardResponse
from app.database import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/rewards")

@router.get("/",response_model=list[RewardResponse])
def get_rewards(
    user : User = Depends(get_current_user),
    db : Session = Depends(get_db)
):
    user_reward = db.query(Reward).filter(Reward.user_id==user.id).all()

    return user_reward

@router.post("/claim")
def claim_reward(
    reward : RewardClaim,
    user : User = Depends(get_current_user),
    db : Session = Depends(get_db)
):
    existing_reward = db.query(Reward).filter(
        Reward.user_id == user.id,
        Reward.badge == reward.badge
    ).first()

    if existing_reward is not None:
        raise HTTPException(
            status_code=409,
            detail="Reward already claimed"
        )

    new_reward = Reward(
        user_id=user.id,
        badge=reward.badge
    )

    db.add(new_reward)
    db.commit()
    db.refresh(new_reward)

    return {"ok": True}