import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

LOG_DIR = Path.home() / ".file-organizer"
LOG_FILE = LOG_DIR / "activity_log.csv"

FIELDS = ["timestamp", "action", "file_name", "source_path", "dest_path", "model", "confidence", "status", "error"]
MAX_LOG_ROWS = 10_000


def _ensure_log_file():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    if not LOG_FILE.exists():
        with open(LOG_FILE, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()


def log_action(
    action: str,
    file_name: str,
    source_path: str = "",
    dest_path: str = "",
    model: str = "",
    confidence: str = "",
    status: str = "success",
    error: str = "",
):
    _ensure_log_file()
    with open(LOG_FILE, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writerow({
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "action": action,
            "file_name": file_name,
            "source_path": source_path,
            "dest_path": dest_path,
            "model": model,
            "confidence": confidence,
            "status": status,
            "error": error,
        })
    _trim_log()


def _trim_log():
    """Keep only the most recent MAX_LOG_ROWS entries."""
    if not LOG_FILE.exists():
        return
    rows = []
    with open(LOG_FILE, "r", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if len(rows) > MAX_LOG_ROWS:
        rows = rows[-MAX_LOG_ROWS:]
        with open(LOG_FILE, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)


def read_log() -> list[dict]:
    if not LOG_FILE.exists():
        return []
    with open(LOG_FILE, "r", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader)


def clear_log():
    """Clear all log entries."""
    with open(LOG_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
