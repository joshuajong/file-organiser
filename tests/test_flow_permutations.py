"""
Tests for all permutations of user actions on the Done screen.

After files are copied, the user can perform these actions in any order:
- Undo (remove copies from destination)
- Delete (remove originals from source)
- Restore (copy from destination back to source)
- Rerun (copy from source to destination again)

These tests verify that every permutation leaves the filesystem in a correct state
and that operations fail gracefully when files are missing.
"""
import pytest
from pathlib import Path
from file_ops import (
    execute_operations, undo_operations, delete_sources,
    restore_to_source, resolve_conflict,
)


@pytest.fixture
def workspace(tmp_path):
    """
    Create a realistic workspace with source files and destination structure.
    Returns (source_dir, dest_dir, operations_list).
    """
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    source.mkdir()
    dest.mkdir()
    (dest / "Documents").mkdir()

    # Create source files
    (source / "report.txt").write_text("financial report")
    (source / "notes.md").write_text("meeting notes")

    # Create a source folder
    proj = source / "project"
    proj.mkdir()
    (proj / "main.py").write_text("print('hello')")

    ops = [
        {"source_path": str(source / "report.txt"), "dest_folder": "Documents", "item_type": "file"},
        {"source_path": str(source / "notes.md"), "dest_folder": "Documents", "item_type": "file"},
        {"source_path": str(source / "project"), "dest_folder": "Documents", "item_type": "folder"},
    ]

    return source, dest, ops


def files_in(directory: Path) -> set:
    """Return set of relative paths of all files under directory."""
    result = set()
    if directory.exists():
        for p in directory.rglob("*"):
            if p.is_file():
                result.add(str(p.relative_to(directory)))
    return result


def assert_source_intact(source: Path):
    """Assert all original source files exist."""
    assert (source / "report.txt").exists()
    assert (source / "notes.md").exists()
    assert (source / "project" / "main.py").exists()


def assert_source_empty(source: Path):
    """Assert original source files are gone."""
    assert not (source / "report.txt").exists()
    assert not (source / "notes.md").exists()
    assert not (source / "project").exists()


def assert_dest_has_copies(dest: Path):
    """Assert destination has the copied files."""
    assert (dest / "Documents" / "report.txt").exists()
    assert (dest / "Documents" / "notes.md").exists()
    assert (dest / "Documents" / "project" / "main.py").exists()


def assert_dest_clean(dest: Path):
    """Assert destination has no copied files (folder structure may remain)."""
    assert not (dest / "Documents" / "report.txt").exists()
    assert not (dest / "Documents" / "notes.md").exists()
    assert not (dest / "Documents" / "project").exists()


# ============================================================
# Basic single-action tests
# ============================================================

class TestCopyOnly:
    def test_copy_preserves_source(self, workspace):
        source, dest, ops = workspace
        results, undo_paths = execute_operations(ops, str(dest))
        assert all(r.success for r in results)
        assert_source_intact(source)
        assert_dest_has_copies(dest)

    def test_copy_content_matches(self, workspace):
        source, dest, ops = workspace
        execute_operations(ops, str(dest))
        assert (dest / "Documents" / "report.txt").read_text() == "financial report"
        assert (dest / "Documents" / "notes.md").read_text() == "meeting notes"
        assert (dest / "Documents" / "project" / "main.py").read_text() == "print('hello')"


class TestUndoOnly:
    def test_undo_removes_copies(self, workspace):
        source, dest, ops = workspace
        _, undo_paths = execute_operations(ops, str(dest))
        errors = undo_operations(undo_paths)
        assert errors == []
        assert_source_intact(source)
        assert_dest_clean(dest)


class TestDeleteOnly:
    def test_delete_removes_source(self, workspace):
        source, dest, ops = workspace
        results, _ = execute_operations(ops, str(dest))
        source_paths = [r.source_path for r in results if r.success]
        errors = delete_sources(source_paths)
        assert errors == []
        assert_source_empty(source)
        assert_dest_has_copies(dest)


# ============================================================
# Two-action permutations
# ============================================================

class TestCopyThenUndoThenDelete:
    """Copy -> Undo -> Delete: source files still exist (undo doesn't touch source)."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, undo_paths = execute_operations(ops, str(dest))
        assert_dest_has_copies(dest)

        # Undo
        undo_operations(undo_paths)
        assert_dest_clean(dest)
        assert_source_intact(source)

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        errors = delete_sources(source_paths)
        assert errors == []
        assert_source_empty(source)
        assert_dest_clean(dest)


class TestCopyThenDeleteThenUndo:
    """Copy -> Delete source -> Undo copies: both locations end up empty."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, undo_paths = execute_operations(ops, str(dest))

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)
        assert_source_empty(source)
        assert_dest_has_copies(dest)

        # Undo copies
        undo_operations(undo_paths)
        assert_source_empty(source)
        assert_dest_clean(dest)


class TestCopyThenDeleteThenRestore:
    """Copy -> Delete source -> Restore: source comes back from destination."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, _ = execute_operations(ops, str(dest))

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)
        assert_source_empty(source)

        # Restore
        restore_ops = [{"dest_path": r.dest_path, "source_path": r.source_path}
                       for r in results if r.success]
        errors = restore_to_source(restore_ops)
        assert errors == []
        assert_source_intact(source)
        assert_dest_has_copies(dest)  # dest copies still there too


class TestCopyThenUndoThenRerun:
    """Copy -> Undo -> Copy again: destination has files again."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # First copy
        _, undo_paths = execute_operations(ops, str(dest))
        assert_dest_has_copies(dest)

        # Undo
        undo_operations(undo_paths)
        assert_dest_clean(dest)

        # Second copy
        results2, undo_paths2 = execute_operations(ops, str(dest))
        assert all(r.success for r in results2)
        assert_dest_has_copies(dest)
        assert_source_intact(source)


# ============================================================
# Three-action permutations (the tricky ones)
# ============================================================

class TestCopyDeleteRestoreUndo:
    """Copy -> Delete source -> Restore source -> Undo copies."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, undo_paths = execute_operations(ops, str(dest))

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)

        # Restore source from destination
        restore_ops = [{"dest_path": r.dest_path, "source_path": r.source_path}
                       for r in results if r.success]
        restore_to_source(restore_ops)
        assert_source_intact(source)

        # Undo copies from destination
        undo_operations(undo_paths)
        assert_source_intact(source)
        assert_dest_clean(dest)


class TestCopyDeleteUndoRestore:
    """Copy -> Delete source -> Undo copies -> Restore: should fail (nothing in dest)."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, undo_paths = execute_operations(ops, str(dest))

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)

        # Undo copies (now both source and dest are empty)
        undo_operations(undo_paths)
        assert_source_empty(source)
        assert_dest_clean(dest)

        # Restore should fail — nothing left in destination
        restore_ops = [{"dest_path": r.dest_path, "source_path": r.source_path}
                       for r in results if r.success]
        errors = restore_to_source(restore_ops)
        assert len(errors) == 3  # all 3 files should fail
        assert_source_empty(source)


class TestCopyUndoDeleteRerun:
    """Copy -> Undo -> Delete source -> Rerun: should fail (source gone)."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Copy
        results, undo_paths = execute_operations(ops, str(dest))

        # Undo
        undo_operations(undo_paths)

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)

        # Rerun should fail — source files are gone
        results2, undo_paths2 = execute_operations(ops, str(dest))
        assert all(not r.success for r in results2)
        assert len(undo_paths2) == 0


# ============================================================
# Double-action edge cases
# ============================================================

class TestDoubleUndo:
    """Undo twice: second undo should report errors (files already gone)."""
    def test_flow(self, workspace):
        source, dest, ops = workspace
        _, undo_paths = execute_operations(ops, str(dest))

        errors1 = undo_operations(undo_paths)
        assert errors1 == []

        errors2 = undo_operations(undo_paths)
        assert len(errors2) == 3  # all 3 paths not found

        # Source should be untouched throughout
        assert_source_intact(source)


class TestDoubleDelete:
    """Delete source twice: second delete should report errors."""
    def test_flow(self, workspace):
        source, dest, ops = workspace
        results, _ = execute_operations(ops, str(dest))
        source_paths = [r.source_path for r in results if r.success]

        errors1 = delete_sources(source_paths)
        assert errors1 == []

        errors2 = delete_sources(source_paths)
        assert len(errors2) == 3


class TestDoubleRestore:
    """Restore twice: second restore should fail (source already exists)."""
    def test_flow(self, workspace):
        source, dest, ops = workspace
        results, _ = execute_operations(ops, str(dest))

        # Delete source
        source_paths = [r.source_path for r in results if r.success]
        delete_sources(source_paths)

        restore_ops = [{"dest_path": r.dest_path, "source_path": r.source_path}
                       for r in results if r.success]

        errors1 = restore_to_source(restore_ops)
        assert errors1 == []

        # Second restore: source files already exist, should error
        errors2 = restore_to_source(restore_ops)
        assert len(errors2) == 3


class TestDoubleCopy:
    """Copy twice: conflict resolution should create _1 suffixed copies."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        execute_operations(ops, str(dest))
        results2, _ = execute_operations(ops, str(dest))

        assert all(r.success for r in results2)
        # Second copies should have _1 suffix
        assert (dest / "Documents" / "report_1.txt").exists()
        assert (dest / "Documents" / "notes_1.md").exists()
        assert (dest / "Documents" / "project_1").exists()


# ============================================================
# Full cycle tests
# ============================================================

class TestFullCycleCopyDeleteRestoreRerun:
    """Complete cycle: copy -> delete -> restore -> delete again -> copy again."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Round 1: copy
        results1, undo1 = execute_operations(ops, str(dest))
        assert_dest_has_copies(dest)
        assert_source_intact(source)

        # Delete originals
        source_paths = [r.source_path for r in results1 if r.success]
        delete_sources(source_paths)
        assert_source_empty(source)

        # Restore from destination
        restore_ops = [{"dest_path": r.dest_path, "source_path": r.source_path}
                       for r in results1 if r.success]
        restore_to_source(restore_ops)
        assert_source_intact(source)

        # Undo round 1 copies
        undo_operations(undo1)
        assert_dest_clean(dest)
        assert_source_intact(source)

        # Round 2: copy again (fresh)
        results2, undo2 = execute_operations(ops, str(dest))
        assert all(r.success for r in results2)
        assert_dest_has_copies(dest)
        assert_source_intact(source)


class TestPartialFailureRecovery:
    """If one file fails during copy, others should still succeed."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Delete one source file before copy
        (source / "notes.md").unlink()

        results, undo_paths = execute_operations(ops, str(dest))
        successes = [r for r in results if r.success]
        failures = [r for r in results if not r.success]

        assert len(successes) == 2  # report.txt and project
        assert len(failures) == 1   # notes.md
        assert failures[0].file_name == "notes.md"
        assert len(undo_paths) == 2

        # Undo should only remove the 2 successful copies
        errors = undo_operations(undo_paths)
        assert errors == []
        assert not (dest / "Documents" / "report.txt").exists()
        assert not (dest / "Documents" / "project").exists()


class TestCopyWithPreexistingDestFiles:
    """If destination already has files with same names, conflict resolution kicks in."""
    def test_flow(self, workspace):
        source, dest, ops = workspace

        # Put a file in dest with same name
        (dest / "Documents" / "report.txt").write_text("old report")

        results, undo_paths = execute_operations(ops, str(dest))
        assert all(r.success for r in results)

        # Original dest file should be untouched
        assert (dest / "Documents" / "report.txt").read_text() == "old report"
        # New copy should have _1 suffix
        assert (dest / "Documents" / "report_1.txt").exists()
        assert (dest / "Documents" / "report_1.txt").read_text() == "financial report"

        # Undo should only remove _1 file, not the pre-existing one
        undo_operations(undo_paths)
        assert (dest / "Documents" / "report.txt").exists()  # pre-existing stays
        assert (dest / "Documents" / "report.txt").read_text() == "old report"
        assert not (dest / "Documents" / "report_1.txt").exists()
