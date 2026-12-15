from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List
from datetime import date

class WorkoutCreate(BaseModel):
    date: date
    duration_mins: Optional[int] = None
    notes: Optional[str] = None

class WorkoutResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    date: date
    duration_mins: Optional[int]
    notes: Optional[str]

class ExerciseLog(BaseModel):
    session_id: int
    name: str = Field(min_length=1, max_length=80)
    sets: int = Field(ge=1, le=100)
    reps: int = Field(ge=1, le=1000)
    weight_kg: float = Field(ge=0, le=1000)

class ExerciseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sets: int
    reps: int
    weight_kg: float
    new_pr: bool = False