"""Application configuration constants and storage path helpers."""
from pathlib import Path

APP_NAME = "Traffic Legal Library"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LIBRARY_PATH = DATA_DIR / "library.json"


def ensure_directories():
    """Ensure local data directory exists."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
