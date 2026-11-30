from pathlib import Path

# Application-wide metadata and local data paths.
APP_NAME = "TrafficLaw Library"
APP_VERSION = "1.1.0"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PDF_DIR = DATA_DIR / "documents"
DB_PATH = DATA_DIR / "trafficlaw.db"

# Create the storage directories when the application imports configuration.
for folder in (DATA_DIR, PDF_DIR):
    folder.mkdir(parents=True, exist_ok=True)
