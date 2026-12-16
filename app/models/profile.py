from sqlalchemy import Column, Integer, Float, String, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

class UserProfile(Base):
    __tablename__ = "profiles"

    id               = Column(Integer, primary_key=True, index=True)
    user_id          = Column(Integer, ForeignKey("users.id"), unique=True)
    age              = Column(Integer, nullable=False)
    weight_kg        = Column(Float, nullable=False)
    height_cm        = Column(Float, nullable=False)
    fitness_goal     = Column(String, nullable=True)
    experience_level = Column(String, nullable=True)

    user = relationship("User", back_populates="profile")

    @property
    def is_calibrated(self) -> bool:
        # The calibration screen only collects weight and height.
        return bool(self.weight_kg) and bool(self.height_cm)
