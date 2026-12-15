from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.routine import Routine, RoutineExercise
from app.models.user import User
from app.routers.users import get_current_user

router = APIRouter(prefix="/routines", tags=["Routines"])

MAX_ROUTINES = 30


class RoutineExerciseIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    sets: int = Field(default=3, ge=1, le=20)
    reps: int = Field(default=10, ge=1, le=100)
    weight_kg: Optional[float] = Field(default=None, ge=0, le=1000)


class RoutineIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    exercises: List[RoutineExerciseIn] = Field(default_factory=list, max_length=30)


class RoutineExerciseOut(RoutineExerciseIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    position: int


class RoutineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    exercises: List[RoutineExerciseOut]


def _own(db: Session, user: User, routine_id: int) -> Routine:
    r = db.query(Routine).filter(Routine.id == routine_id, Routine.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Routine not found")
    return r


def _set_exercises(r: Routine, items: List[RoutineExerciseIn]) -> None:
    r.exercises = [RoutineExercise(position=i, **ex.model_dump()) for i, ex in enumerate(items)]


@router.get("", response_model=List[RoutineOut])
def list_routines(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Routine).filter(Routine.user_id == user.id).order_by(Routine.name).all()


@router.post("", response_model=RoutineOut)
def create_routine(data: RoutineIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if db.query(Routine).filter(Routine.user_id == user.id).count() >= MAX_ROUTINES:
        raise HTTPException(status_code=400, detail=f"You can save up to {MAX_ROUTINES} routines")
    r = Routine(user_id=user.id, name=data.name.strip())
    _set_exercises(r, data.exercises)
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.put("/{routine_id}", response_model=RoutineOut)
def update_routine(routine_id: int, data: RoutineIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _own(db, user, routine_id)
    r.name = data.name.strip()
    _set_exercises(r, data.exercises)
    db.commit()
    db.refresh(r)
    return r


@router.delete("/{routine_id}")
def delete_routine(routine_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(_own(db, user, routine_id))
    db.commit()
    return {"message": "Deleted"}
