import logging
from logging.handlers import RotatingFileHandler

from .config import settings


def setup_logging() -> None:
    """Rotating local log. Log messages must never contain names, messages or other personal data."""
    log = logging.getLogger("networkpilot")
    if log.handlers:
        return
    log_dir = settings.data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    fh = RotatingFileHandler(log_dir / "networkpilot.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(fh)
    log.addHandler(logging.StreamHandler())
