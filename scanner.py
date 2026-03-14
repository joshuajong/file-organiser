from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import os
import mimetypes
import zipfile

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".html", ".css",
    ".xml", ".yaml", ".yml", ".log", ".cfg", ".ini", ".toml", ".jsx", ".tsx",
    ".sh", ".bash", ".zsh", ".rb", ".java", ".c", ".cpp", ".h", ".hpp",
    ".go", ".rs", ".swift", ".kt", ".sql", ".r", ".m", ".env", ".gitignore",
}

MAX_PREVIEW_CHARS = 500
MAX_DEPTH = 5


@dataclass
class FileItem:
    name: str
    path: str
    extension: str
    size_bytes: int
    item_type: str  # "file" | "folder" | "zip"
    content_preview: Optional[str] = None

    @property
    def size_human(self) -> str:
        size = self.size_bytes
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    @property
    def icon(self) -> str:
        if self.item_type == "folder":
            return "\U0001F4C1"
        if self.item_type == "zip":
            return "\U0001F4E6"
        return "\U0001F4C4"


def _get_dir_size(path: Path) -> int:
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file():
                try:
                    total += entry.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total


def _read_text_preview(path: Path) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read(MAX_PREVIEW_CHARS)
    except (OSError, UnicodeDecodeError):
        return None


def _read_zip_preview(path: Path) -> Optional[str]:
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()[:30]
            return "ZIP contents: " + ", ".join(names)
    except (zipfile.BadZipFile, OSError):
        return None


def scan_source(source_path: str) -> list[FileItem]:
    """Scan top-level items in the source folder."""
    source = Path(source_path)
    if not source.is_dir():
        return []

    items = []
    try:
        entries = sorted(source.iterdir(), key=lambda e: e.name.lower())
    except OSError:
        return []

    for entry in entries:
        # Skip hidden files
        if entry.name.startswith("."):
            continue

        try:
            if entry.is_dir():
                items.append(FileItem(
                    name=entry.name,
                    path=str(entry),
                    extension="",
                    size_bytes=_get_dir_size(entry),
                    item_type="folder",
                ))
            elif entry.is_file():
                ext = entry.suffix.lower()
                size = entry.stat().st_size
                preview = None

                if ext == ".zip":
                    preview = _read_zip_preview(entry)
                    items.append(FileItem(
                        name=entry.name,
                        path=str(entry),
                        extension=ext,
                        size_bytes=size,
                        item_type="zip",
                        content_preview=preview,
                    ))
                else:
                    if ext in TEXT_EXTENSIONS:
                        preview = _read_text_preview(entry)
                    items.append(FileItem(
                        name=entry.name,
                        path=str(entry),
                        extension=ext,
                        size_bytes=size,
                        item_type="file",
                        content_preview=preview,
                    ))
        except OSError:
            continue

    return items


def scan_destination(dest_path: str) -> list[str]:
    """Recursively scan destination folder and return all subfolder paths (relative)."""
    dest = Path(dest_path)
    if not dest.is_dir():
        return []

    folders = []

    def _walk(current: Path, relative: str, depth: int):
        if depth > MAX_DEPTH:
            return
        try:
            for entry in sorted(current.iterdir(), key=lambda e: e.name.lower()):
                if entry.is_dir() and not entry.name.startswith("."):
                    rel = f"{relative}/{entry.name}" if relative else entry.name
                    folders.append(rel)
                    _walk(entry, rel, depth + 1)
        except OSError:
            pass

    _walk(dest, "", 0)
    return folders
