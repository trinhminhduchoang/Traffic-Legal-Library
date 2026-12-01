"""Application configuration constants and storage path helpers."""
from pathlib import Path

APP_NAME = "TrafficLaw Library"
APP_VERSION = "1.1.0"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "documents"
LIBRARY_PATH = DATA_DIR / "library.json"


def ensure_directories():
    """Ensure local data and document directories exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
