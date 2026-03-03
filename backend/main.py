"""
FastAPI application entry point for the AI Flashcards backend.

Sets up CORS, static file serving, includes all routers,
and initializes the database on startup.

Run with: python main.py
Or: uvicorn main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings
from database import init_db
from routers import cards, import_export, learning, quiz, sets


# --- Lifespan Event Handler ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize resources on startup, clean up on shutdown."""
    init_db()
    print("[OK] Database initialized")
    print(f"[OK] Static files: {settings.STATIC_DIR}")
    print(f"[OK] Images dir: {settings.IMAGES_DIR}")
    yield


# --- Application Factory ---

app = FastAPI(
    title="AI Flashcards API",
    description=(
        "Backend API for the AI-powered flashcard application. "
        "Supports CRUD operations, AI content generation, "
        "spaced repetition learning, and set import/export."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# --- CORS Middleware ---
# Allow the React dev server to make requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",   # Alternative dev port
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Static Files ---
# Serve generated images from /static/images
static_dir = Path(settings.STATIC_DIR)
static_dir.mkdir(parents=True, exist_ok=True)
settings.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# --- Routers ---
# Include all feature routers. To add new features,
# create a new router module and include it here.
app.include_router(sets.router)
app.include_router(cards.router)
app.include_router(learning.router)
app.include_router(quiz.router)
app.include_router(import_export.router)


# --- Health Check ---

@app.get("/api/health", tags=["System"])
def health_check():
    """Simple health check endpoint."""
    return {"status": "ok", "version": "1.0.0"}


# --- Entry Point ---

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
