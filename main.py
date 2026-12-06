"""Application entry point for Traffic Legal Library."""
import logging

from config import BASE_DIR, ensure_directories
from gui.app import TrafficLawApp


def configure_logging():
    """Initialize local file logging under logs/trafficlaw.log."""
    ensure_directories()
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_dir / "trafficlaw.log",
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        encoding="utf-8",
    )


if __name__ == "__main__":
    configure_logging()
    try:
        TrafficLawApp().mainloop()
    except Exception:
        logging.exception("Fatal application error")
        raise
