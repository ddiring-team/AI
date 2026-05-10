from fastapi import FastAPI

from app.api.v1.routers import router as ai_router
from app.core.logging import setup_logging


setup_logging()

app = FastAPI(title="ddiring-AI")
app.include_router(ai_router, prefix="/ai")


@app.get("/")
def read_root():
    return {"message": "Hello World"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
