from fastapi import FastAPI

app = FastAPI(title="ddiring-AI")

@app.get("/")
def read_root():
    return {"message": "Hello World"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
