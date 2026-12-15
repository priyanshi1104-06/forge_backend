# Import every model so Base.metadata is complete (used by Alembic).
from app.models.user import User  # noqa: F401
from app.models.profile import UserProfile  # noqa: F401
from app.models.workout import WorkoutSession  # noqa: F401
from app.models.exercise import Exercise  # noqa: F401
from app.models.record import PersonalRecord  # noqa: F401
from app.models.ai_recommendation import AIRecommendation  # noqa: F401
from app.models.refresh_token import RefreshToken  # noqa: F401
from app.models.body_checkin import BodyCheckin  # noqa: F401
from app.models.routine import Routine, RoutineExercise  # noqa: F401
from app.models.coach_message import CoachMessage  # noqa: F401
from app.models.notification import Notification, PushToken  # noqa: F401
