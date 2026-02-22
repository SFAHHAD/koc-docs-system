"""KOC Docs - Logging"""
import logging
import sys
from pathlib import Path
from config import DATA_DIR

LOG_FILE = DATA_DIR / "koc_docs.log"

def setup_logger(name="koc"):
    log = logging.getLogger(name)
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    # Console (UTF-8 for Arabic on Windows)
    ch = logging.StreamHandler(sys.stdout)
    try:
        ch.stream.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ch.setFormatter(fmt)
    log.addHandler(ch)
    # File
    try:
        fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except Exception:
        pass
    return log

log = setup_logger()
