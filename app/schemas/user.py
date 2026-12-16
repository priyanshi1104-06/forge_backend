from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name can't be empty")
        return value


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class RefreshRequest(BaseModel):
    refresh_token: str


class ProfileUpdate(BaseModel):
    age: Optional[int] = Field(default=None, ge=10, le=100)
    weight_kg: Optional[float] = Field(default=None, gt=20, le=400)
    height_cm: Optional[float] = Field(default=None, gt=80, le=260)
    fitness_goal: Optional[str] = Field(default=None, max_length=100)
    experience_level: Optional[str] = Field(default=None, max_length=50)
    date_of_birth: Optional[date] = None

    @field_validator("date_of_birth")
    @classmethod
    def sensible_dob(cls, value):
        if value is None:
            return value
        today = date.today()
        age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
        if not 10 <= age <= 100:
            raise ValueError("Date of birth must give an age between 10 and 100")
        return value

    @field_validator("weight_kg", "height_cm")
    @classmethod
    def not_cleared(cls, value):
        # Runs only when the field is sent. Height and weight can be changed but not emptied,
        # because the app needs them (BMI, coach context, is_calibrated).
        if value is None:
            raise ValueError("Height and weight can't be empty")
        return value


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    age: Optional[int] = Field(default=None, validation_alias="current_age")
    date_of_birth: Optional[date] = None
    weight_kg: Optional[float]
    height_cm: Optional[float]
    fitness_goal: Optional[str]
    experience_level: Optional[str]
    is_calibrated: bool = False
