"""Central settings for AI-Hangover, loaded from the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read key=value pairs from .env into the environment (does nothing if .env is missing).
load_dotenv()

# Groq: primary LLM provider.
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL")

# Gemini: fallback LLM provider.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL")

# Qdrant: vector DB. Empty URL means run locally inside DATA_DIR.
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "ai_hangover")

# Folder where the vector DB and graph files are stored (default: "data").
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))

# Make sure the data folder exists so the stores can write to it.
DATA_DIR.mkdir(parents=True, exist_ok=True)
