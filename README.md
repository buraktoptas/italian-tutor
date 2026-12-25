
# Italian Tutor

A personal AI-powered Italian language learning assistant focused
on real-time voice conversations and adaptive learning.

## Features

- Real-time Italian voice conversations
- Automatic turn-taking
- Conversation transcription
- Grammar and pronunciation analysis
- Natural Italian expression suggestions
- Personalized vocabulary learning
- Adaptive learning
- Personalized lessons
- Spaced repetition
- Progress tracking
- Mobile-first interface

## Technology Stack

- Python 3.12
- FastAPI
- Google Gemini API
- Pydantic
- HTML, CSS and JavaScript
- WebSocket and Web Audio API
- Supabase (planned)
- Pytest

## Project Structure

    italian-tutor/
    ├── backend/
    │   ├── __init__.py
    │   ├── config.py
    │   ├── main.py
    │   └── services/
    │       ├── __init__.py
    │       └── live_conversation.py
    ├── frontend/
    │   ├── index.html
    │   ├── styles.css
    │   ├── app.js
    │   └── audio.js
    ├── tests/
    │   └── test_health.py
    ├── check_gemini.py
    ├── check_gemini_live.py
    ├── check_gemini_analysis.py
    ├── .env.example
    ├── .gitignore
    ├── requirements.txt
    ├── PROJECT_SPEC.md
    └── README.md

## Local Setup

Create a virtual environment:

    py -3.12 -m venv .venv

Activate the virtual environment:

    .\.venv\Scripts\Activate.ps1

Install dependencies:

    python -m pip install -r requirements.txt

Create the environment file:

    Copy-Item .env.example .env

Configure the Gemini API key and model names in .env.

Never commit the .env file.

## Run the Application

    python -m uvicorn backend.main:app --reload

Health endpoint:

    http://127.0.0.1:8000/health

## API Validation

    python check_gemini.py
    python check_gemini_live.py
    python check_gemini_analysis.py

## Run Tests

    python -m pytest

## Development Status

- [x] Development environment
- [x] FastAPI setup
- [x] Gemini API authentication
- [x] Gemini Live connection
- [x] AI audio generation
- [x] AI output transcription
- [x] Structured grammar analysis
- [x] API token usage reporting
- [ ] Real-time microphone streaming
- [ ] Bidirectional voice conversation
- [ ] Conversation recording
- [ ] Post-conversation analysis engine
- [ ] Database integration
- [ ] Adaptive learning
- [ ] Lessons and spaced repetition
- [ ] Progress tracking
- [ ] Mobile PWA
- [ ] Production deployment

## Cost Policy

The project targets zero monthly operating costs.

Free-tier availability and actual usage limits must be validated.

Paid services must not be enabled without explicit approval.

## Project Specification

See PROJECT_SPEC.md for the complete requirements,
architecture and development roadmap.
