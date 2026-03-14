import os
import pytest
from pathlib import Path
from file_ops import execute_operations, undo_operations, delete_sources, restore_to_source, resolve_conflict


@pytest.fixture
def setup_dirs(tmp_path):
    """Create source files and destination structure."""
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    source.mkdir()
    dest.mkdir()
    (dest / "Documents").mkdir()

    # Create source files
    (source / "report.txt").write_text("hello")
    (source / "notes.md").write_text("world")

    # Create a source folder
    proj = source / "my-project"
    proj.mkdir()
    (proj / "index.html").write_text("<html></html>")

    return source, dest


class TestResolveConflict:
    def test_no_conflict(self, tmp_path):
        path = tmp_path / "file.txt"
        assert resolve_conflict(path) == path

    def test_single_conflict(self, tmp_path):
        (tmp_path / "file.txt").write_text("existing")
        result = resolve_conflict(tmp_path / "file.txt")
        assert result == tmp_path / "file_1.txt"

    def test_multiple_conflicts(self, tmp_path):
        (tmp_path / "file.txt").write_text("a")
        (tmp_path / "file_1.txt").write_text("b")
        (tmp_path / "file_2.txt").write_text("c")
        result = resolve_conflict(tmp_path / "file.txt")
        assert result == tmp_path / "file_3.txt"

    def test_folder_conflict(self, tmp_path):
        (tmp_path / "folder").mkdir()
        result = resolve_conflict(tmp_path / "folder")
        assert result == tmp_path / "folder_1"


class TestExecuteOperations:
    def test_copy_file(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        results, undo_paths = execute_operations(ops, str(dest))

        assert len(results) == 1
        assert results[0].success is True
        assert (dest / "Documents" / "report.txt").exists()
        assert (dest / "Documents" / "report.txt").read_text() == "hello"
        # Original still exists
        assert (source / "report.txt").exists()

    def test_copy_folder(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "my-project"),
                "dest_folder": "Documents", "item_type": "folder"}]
        results, undo_paths = execute_operations(ops, str(dest))

        assert results[0].success is True
        assert (dest / "Documents" / "my-project" / "index.html").exists()

    def test_creates_dest_subfolder(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents/NewFolder", "item_type": "file"}]
        results, undo_paths = execute_operations(ops, str(dest))

        assert results[0].success is True
        assert (dest / "Documents" / "NewFolder" / "report.txt").exists()

    def test_conflict_resolution(self, setup_dirs):
        source, dest = setup_dirs
        # Copy file twice
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        execute_operations(ops, str(dest))
        results, _ = execute_operations(ops, str(dest))

        assert results[0].success is True
        assert (dest / "Documents" / "report_1.txt").exists()

    def test_missing_source_file(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "nonexistent.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        results, undo_paths = execute_operations(ops, str(dest))

        assert results[0].success is False
        assert "not found" in results[0].error.lower()
        assert len(undo_paths) == 0

    def test_multiple_operations(self, setup_dirs):
        source, dest = setup_dirs
        ops = [
            {"source_path": str(source / "report.txt"),
             "dest_folder": "Documents", "item_type": "file"},
            {"source_path": str(source / "notes.md"),
             "dest_folder": "Documents", "item_type": "file"},
        ]
        results, undo_paths = execute_operations(ops, str(dest))

        assert all(r.success for r in results)
        assert len(undo_paths) == 2

    def test_undo_paths_returned(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        results, undo_paths = execute_operations(ops, str(dest))

        assert len(undo_paths) == 1
        assert Path(undo_paths[0]).exists()


class TestUndoOperations:
    def test_undo_removes_copied_files(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        _, undo_paths = execute_operations(ops, str(dest))

        assert (dest / "Documents" / "report.txt").exists()
        errors = undo_operations(undo_paths)
        assert errors == []
        assert not (dest / "Documents" / "report.txt").exists()

    def test_undo_removes_copied_folders(self, setup_dirs):
        source, dest = setup_dirs
        ops = [{"source_path": str(source / "my-project"),
                "dest_folder": "Documents", "item_type": "folder"}]
        _, undo_paths = execute_operations(ops, str(dest))

        errors = undo_operations(undo_paths)
        assert errors == []
        assert not (dest / "Documents" / "my-project").exists()

    def test_undo_nonexistent_path(self):
        errors = undo_operations(["/nonexistent/file.txt"])
        assert len(errors) == 1


class TestDeleteSources:
    def test_deletes_source_files(self, setup_dirs):
        source, dest = setup_dirs
        paths = [str(source / "report.txt"), str(source / "notes.md")]
        errors = delete_sources(paths)

        assert errors == []
        assert not (source / "report.txt").exists()
        assert not (source / "notes.md").exists()

    def test_deletes_source_folder(self, setup_dirs):
        source, dest = setup_dirs
        errors = delete_sources([str(source / "my-project")])

        assert errors == []
        assert not (source / "my-project").exists()

    def test_nonexistent_source(self):
        errors = delete_sources(["/nonexistent/file.txt"])
        assert len(errors) == 1


class TestRestoreToSource:
    def test_restores_files_to_source(self, setup_dirs):
        source, dest = setup_dirs
        # Copy file to dest
        ops = [{"source_path": str(source / "report.txt"),
                "dest_folder": "Documents", "item_type": "file"}]
        results, _ = execute_operations(ops, str(dest))

        # Delete source
        os.remove(str(source / "report.txt"))
        assert not (source / "report.txt").exists()

        # Restore
        restore_ops = [{"dest_path": results[0].dest_path,
                        "source_path": str(source / "report.txt")}]
        errors = restore_to_source(restore_ops)

        assert errors == []
        assert (source / "report.txt").exists()
        assert (source / "report.txt").read_text() == "hello"

    def test_restore_missing_dest_file(self, setup_dirs):
        source, dest = setup_dirs
        restore_ops = [{"dest_path": "/nonexistent/file.txt",
                        "source_path": str(source / "file.txt")}]
        errors = restore_to_source(restore_ops)
        assert len(errors) == 1
