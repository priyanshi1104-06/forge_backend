from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Routine(Base):
    __tablename__ = "routines"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name       = Column(String(60), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    exercises = relationship(
        "RoutineExercise", back_populates="routine",
        cascade="all, delete-orphan", passive_deletes=True,
        order_by="RoutineExercise.position",
    )


class RoutineExercise(Base):
    __tablename__ = "routine_exercises"

    id         = Column(Integer, primary_key=True, index=True)
    routine_id = Column(Integer, ForeignKey("routines.id", ondelete="CASCADE"), nullable=False, index=True)
    position   = Column(Integer, nullable=False, default=0)
    name       = Column(String(80), nullable=False)
    sets       = Column(Integer, nullable=False, default=3)
    reps       = Column(Integer, nullable=False, default=10)
    weight_kg  = Column(Float, nullable=True)

    routine = relationship("Routine", back_populates="exercises")
