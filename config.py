"""Configuration, all from environment (with sensible dev defaults)."""
import os
from dotenv import load_dotenv

load_dotenv()

# Upstream
OPENROUTER_BASE = os.getenv("OPENROUTER_BASE", "https://openrouter.ai/api/v1").rstrip("/")

# Optional server-side key. If set, it's used ONLY when the client sends no key.
# Leave blank to force bring-your-own-key (BYOK).
SERVER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()

# CORS: comma-separated origins, or "*" for any (dev only).
_origins = os.getenv("ALLOWED_ORIGINS", "*").strip()
ALLOWED_ORIGINS = "*" if _origins == "*" else [o.strip() for o in _origins.split(",") if o.strip()]

# Timeouts / limits
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "60"))
RATE_LIMIT = os.getenv("RATE_LIMIT", "60 per minute")

PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
