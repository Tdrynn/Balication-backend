"""Titik masuk API Balication.

Jalankan dari folder proyek (bukan dari dalam app/):
    uvicorn app.main:app --host 0.0.0.0 --port 3000 --reload
Dokumentasi interaktif otomatis: http://localhost:3000/docs
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import install_handlers
from app.routers import auth, chat, destinations, itineraries, me, routes

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Balication API", version="1.0.0")

origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
install_handlers(app)

app.include_router(auth.router)
app.include_router(destinations.router)
app.include_router(me.router)
app.include_router(itineraries.router)
app.include_router(chat.router)
app.include_router(routes.router)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "llmProvider": get_settings().llm_provider}
