import os
from dotenv import load_dotenv

load_dotenv()


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _database_url() -> str:
    url = _required("DATABASE_URL")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


DATABASE_URL = _database_url()

JWT_SECRET = _required("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", 15))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", 35))
# bcrypt cost: 10 is OWASP's minimum and ~4x faster than passlib's default 12 on a small Lambda CPU.
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", 10))

# Comma-separated list of allowed frontend origins, e.g. "https://forge.netlify.app,http://localhost:5000".
# Empty means allow any origin (fine for local dev).
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]

GROQ_KEY = os.getenv("GROQ_API_KEY")
