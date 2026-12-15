"""AWS Lambda entry point.

- HTTP requests (Lambda Function URL) go to the FastAPI app through Mangum.
- EventBridge schedules send {"forge_job": "warm"} every 5 minutes and
  {"forge_job": "daily"} once a day; those run app.services.jobs directly.
"""
from mangum import Mangum

from app.database import SessionLocal
from app.services import jobs
from main import app

_http = Mangum(app, lifespan="off")


def handler(event, context):
    job = event.get("forge_job") if isinstance(event, dict) else None
    if job:
        db = SessionLocal()
        try:
            if job == "warm":
                return jobs.warm(db)
            if job == "daily":
                return jobs.run_daily(db)
            return {"error": f"unknown job {job}"}
        finally:
            db.close()
    return _http(event, context)
