
from fastapi import FastAPI

app = FastAPI(
    title="NetOps API",
    description="IT Infrastructure and Network Operations Platform",
    version="0.1.0"
)


@app.get("/")
def root():
    return {
        "message": "Welcome to NetOps"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
