from datetime import date

from sqlalchemy import Column, Date, Integer, Float, String, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

class UserProfile(Base):
    __tablename__ = "profiles"

    id               = Column(Integer, primary_key=True, index=True)
    user_id          = Column(Integer, ForeignKey("users.id"), unique=True)
    age              = Column(Integer, nullable=True)
    weight_kg        = Column(Float, nullable=True)
    height_cm        = Column(Float, nullable=True)
    fitness_goal     = Column(String, nullable=True)
    experience_level = Column(String, nullable=True)
    date_of_birth    = Column(Date, nullable=True)

    user = relationship("User", back_populates="profile")

    @property
    def current_age(self):
        """Age from date of birth if we have it, else the old stored age."""
        if self.date_of_birth:
            today = date.today()
            dob = self.date_of_birth
            return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return self.age

    @property
    def is_calibrated(self) -> bool:
        # The calibration screen only collects weight and height.
        return bool(self.weight_kg) and bool(self.height_cm)
