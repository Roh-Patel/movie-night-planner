import os
from dotenv import load_dotenv

load_dotenv()

TMDB_READ_ACCESS_TOKEN = os.getenv("TMDB_READ_ACCESS_TOKEN")
WATCHMODE_API_KEY = os.getenv("WATCHMODE_API_KEY")
WATCHMODE_REGIONS = os.getenv("WATCHMODE_REGIONS", "US,GB,CA")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

if not TMDB_READ_ACCESS_TOKEN or not WATCHMODE_API_KEY or not ANTHROPIC_API_KEY:
    raise RuntimeError(
        "Missing TMDB_READ_ACCESS_TOKEN or WATCHMODE_API_KEY. Check your .env file."
    )
