"""AWS Lambda entry point: wraps the FastAPI app so it can run behind a Lambda Function URL."""
from mangum import Mangum

from main import app

handler = Mangum(app, lifespan="off")
