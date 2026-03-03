"""
Configuration module for the AI Flashcards backend.

Loads environment variables from .env file and provides
a centralized Settings object for the entire application.
Designed for easy extension — add new config fields here.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the backend directory
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """
    Application settings loaded from environment variables.

    Extends easily: add new class attributes and corresponding
    .env entries for any future integrations.
    """

    # --- AI Provider: Google Gemini (Text Generation) ---
    # Get your key at: https://aistudio.google.com/app/apikey
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"
    GEMINI_BASE_URL: str = (
        "https://generativelanguage.googleapis.com/v1beta"
    )

    # --- AI Provider: Hugging Face (Image Generation) ---
    HUGGINGFACE_API_TOKEN: str = os.getenv("HUGGINGFACE_API_TOKEN", "")
    HUGGINGFACE_IMAGE_MODEL: str = (
        "black-forest-labs/FLUX.1-schnell"
    )

    # --- Database ---
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'flashcards.db'}"
    )

    # --- Static files ---
    STATIC_DIR: Path = BASE_DIR / "static"
    IMAGES_DIR: Path = STATIC_DIR / "images"

    # --- Server ---
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEBUG: bool = os.getenv("DEBUG", "true").lower() == "true"


# Singleton settings instance used across the application
settings = Settings()
