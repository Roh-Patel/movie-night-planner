import os
from dotenv import load_dotenv

load_dotenv()

TMDB_READ_ACCESS_TOKEN = os.getenv("TMDB_READ_ACCESS_TOKEN")
WATCHMODE_API_KEY = os.getenv("WATCHMODE_API_KEY")
# `or`, not a getenv default: a blank WATCHMODE_REGION= line in .env yields "".
WATCHMODE_REGION = os.getenv("WATCHMODE_REGION") or "GB"
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

_missing = [
    name
    for name, value in {
        "TMDB_READ_ACCESS_TOKEN": TMDB_READ_ACCESS_TOKEN,
        "WATCHMODE_API_KEY": WATCHMODE_API_KEY,
        "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
    }.items()
    if not value
]
if _missing:
    raise RuntimeError(f"Missing {', '.join(_missing)}. Check your .env file.")
