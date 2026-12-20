from fastapi import FastAPI

app = FastAPI(title="Audit Report Platform")

@app.get("/health")
def health():
    return {"status": "ok"}