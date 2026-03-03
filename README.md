# AI Flashcards

AI Flashcards is a local learning app for creating and studying flashcards with AI-generated explanations, example sentences, and optional images.  
It supports multiple learning modes, including Leitner, Random Loop 2.0 (subset-based progress), and Mixed Quiz.

## Project Origin

This project was created end-to-end by an **AI Agent** (design, implementation, and iterative improvements).

## Tech Stack

- Backend: FastAPI + SQLAlchemy + SQLite
- Frontend: React + Vite
- AI providers:
  - Google Gemini (text generation)
  - DALL-E 3 via Puter.js (image generation, frontend-side)

## Quick Start (Variant 1 + 2)

### Prerequisites

- Python 3.10+ (available as `python`)
- Node.js 18+ and npm
- Windows PowerShell

### Option 1: One command

From project root:

```powershell
.\start.ps1
```

### Option 2: One click

Double-click:

```text
start.bat
```

`start.bat` runs in managed mode: keep that window open and press `Ctrl+C` to automatically stop backend and frontend.

Both options:

- check required tools,
- install dependencies if needed,
- start backend and frontend in separate terminal windows.

Default URLs:

- Frontend: `http://127.0.0.1:5173`
- Backend: `http://127.0.0.1:8000`

## Stopping the App Cleanly

Use one of the following from project root:

```powershell
.\stop.ps1
```

or:

```text
stop.bat
```

The stop script closes backend/frontend listeners by port and removes launcher state, so you do not leave hanging background processes.

## API Keys (.env)

Place your API keys in:

```text
backend/.env
```

Use this format:

```env
GEMINI_API_KEY=your_gemini_api_key
DATABASE_URL=sqlite:///flashcards.db
```

Notes:

- `GEMINI_API_KEY` is used for AI text generation.
- Image generation is currently done in the frontend via Puter.js + DALL-E 3.
- No additional backend API key is required for image generation in the current setup.
- `backend/.env` is ignored by git (do not commit secrets).

## Useful Startup Flags

```powershell
.\start.ps1 -SkipInstall
.\start.ps1 -DryRun
.\start.ps1 -BackendPort 8001 -FrontendPort 5174
```
