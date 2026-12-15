from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer
from sqlalchemy.sql import func

from app.database import Base


class BodyCheckin(Base):
    __tablename__ = "body_checkins"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    date       = Column(Date, nullable=False)
    weight_kg  = Column(Float, nullable=False)
    height_cm  = Column(Float, nullable=True)
    bmi        = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
