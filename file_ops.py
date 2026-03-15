from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import shutil
import os
from activity_log import log_action


@dataclass
class OpResult:
    file_name: str
    source_path: str
    dest_path: str
    success: bool
    error: Optional[str] = None


def resolve_conflict(dest_path: Path) -> Path:
    """If dest_path exists, append _1, _2, etc. before the extension."""
    if not dest_path.exists():
        return dest_path

    stem = dest_path.stem
    suffix = dest_path.suffix
    parent = dest_path.parent
    counter = 1

    while True:
        new_name = f"{stem}_{counter}{suffix}"
        candidate = parent / new_name
        if not candidate.exists():
            return candidate
        counter += 1


def execute_operations(
    operations: list[dict],
    dest_root: str,
    model: str = "",
) -> tuple[list[OpResult], list[str]]:
    """
    Execute file copy operations.

    Each operation dict has: source_path, dest_folder, item_type, confidence (optional).
    Returns (results, undo_paths).
    """
    results = []
    undo_paths = []

    for op in operations:
        source = Path(op["source_path"])
        dest_folder = Path(dest_root) / op["dest_folder"]
        item_type = op["item_type"]
        confidence = op.get("confidence", "")

        try:
            dest_folder.mkdir(parents=True, exist_ok=True)

            dest_path = dest_folder / source.name
            dest_path = resolve_conflict(dest_path)

            if item_type == "folder":
                shutil.copytree(str(source), str(dest_path))
            else:
                shutil.copy2(str(source), str(dest_path))

            undo_paths.append(str(dest_path))
            results.append(OpResult(
                file_name=source.name,
                source_path=str(source),
                dest_path=str(dest_path),
                success=True,
            ))
            log_action("copy", source.name, str(source), str(dest_path),
                       model=model, confidence=confidence)

        except FileNotFoundError:
            results.append(OpResult(
                file_name=source.name, source_path=str(source),
                dest_path="", success=False, error="Source file not found",
            ))
            log_action("copy", source.name, str(source), "",
                       model=model, status="error", error="Source file not found")
        except PermissionError:
            results.append(OpResult(
                file_name=source.name, source_path=str(source),
                dest_path="", success=False, error="Permission denied",
            ))
            log_action("copy", source.name, str(source), "",
                       model=model, status="error", error="Permission denied")
        except OSError as e:
            results.append(OpResult(
                file_name=source.name, source_path=str(source),
                dest_path="", success=False, error=str(e),
            ))
            log_action("copy", source.name, str(source), "",
                       model=model, status="error", error=str(e))

    return results, undo_paths


def undo_operations(undo_paths: list[str]) -> list[str]:
    """Delete previously copied files/folders. Returns list of errors."""
    errors = []
    for path_str in undo_paths:
        path = Path(path_str)
        try:
            if path.is_dir():
                shutil.rmtree(str(path))
                log_action("undo", path.name, dest_path=path_str)
            elif path.is_file():
                os.remove(str(path))
                log_action("undo", path.name, dest_path=path_str)
            else:
                errors.append(f"Not found: {path_str}")
                log_action("undo", path.name, dest_path=path_str,
                           status="error", error="Not found")
        except OSError as e:
            errors.append(f"{path_str}: {e}")
            log_action("undo", path.name, dest_path=path_str,
                       status="error", error=str(e))
    return errors


def delete_sources(source_paths: list[str]) -> list[str]:
    """Delete original source files/folders. Returns list of errors."""
    errors = []
    for path_str in source_paths:
        path = Path(path_str)
        try:
            if path.is_dir():
                shutil.rmtree(str(path))
                log_action("delete_source", path.name, source_path=path_str)
            elif path.is_file():
                os.remove(str(path))
                log_action("delete_source", path.name, source_path=path_str)
            else:
                errors.append(f"Not found: {path_str}")
                log_action("delete_source", path.name, source_path=path_str,
                           status="error", error="Not found")
        except OSError as e:
            errors.append(f"{path_str}: {e}")
            log_action("delete_source", path.name, source_path=path_str,
                       status="error", error=str(e))
    return errors


def restore_to_source(operations: list[dict]) -> list[str]:
    """Copy files from destination back to their original source paths. Returns list of errors."""
    errors = []
    for op in operations:
        dest = Path(op["dest_path"])
        source = Path(op["source_path"])
        try:
            if not dest.exists():
                errors.append(f"Not found in destination: {dest}")
                log_action("restore", source.name, str(source), str(dest),
                           status="error", error="Not found in destination")
                continue
            if source.exists():
                errors.append(f"Already exists in source: {source.name}")
                log_action("restore", source.name, str(source), str(dest),
                           status="error", error="Already exists in source")
                continue
            source.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_dir():
                shutil.copytree(str(dest), str(source))
            else:
                shutil.copy2(str(dest), str(source))
            log_action("restore", source.name, str(source), str(dest))
        except OSError as e:
            errors.append(f"{source.name}: {e}")
            log_action("restore", source.name, str(source), str(dest),
                       status="error", error=str(e))
    return errors
