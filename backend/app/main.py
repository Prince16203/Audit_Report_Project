from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.me import router as me_router      # with the other imports

from app.api.audits import router as audits_router

app = FastAPI(title="Audit Report Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(audits_router)
app.include_router(me_router)                    # under include_router(audits_router)


@app.get("/health")
def health():
    return {"status": "ok"}