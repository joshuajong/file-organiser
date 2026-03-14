import os
import zipfile
import pytest
from pathlib import Path
from scanner import scan_source, scan_destination, FileItem


@pytest.fixture
def source_dir(tmp_path):
    """Create a temporary source directory with test files."""
    # Text file
    (tmp_path / "report.txt").write_text("Q4 Financial Report")
    # CSV file
    (tmp_path / "data.csv").write_text("name,age\nAlice,30")
    # Binary-ish file (no preview expected)
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    # Folder
    sub = tmp_path / "my-project"
    sub.mkdir()
    (sub / "index.html").write_text("<html></html>")
    # Zip file
    zip_path = tmp_path / "archive.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("file1.txt", "hello")
        zf.writestr("file2.txt", "world")
    # Hidden file (should be skipped)
    (tmp_path / ".hidden").write_text("secret")
    return tmp_path


@pytest.fixture
def dest_dir(tmp_path):
    """Create a temporary destination directory with folder structure."""
    (tmp_path / "Documents" / "Work").mkdir(parents=True)
    (tmp_path / "Documents" / "Personal").mkdir(parents=True)
    (tmp_path / "Projects" / "Archive").mkdir(parents=True)
    (tmp_path / "Photos").mkdir()
    return tmp_path


class TestScanSource:
    def test_returns_all_non_hidden_items(self, source_dir):
        items = scan_source(str(source_dir))
        names = {item.name for item in items}
        assert "report.txt" in names
        assert "data.csv" in names
        assert "image.png" in names
        assert "my-project" in names
        assert "archive.zip" in names
        assert ".hidden" not in names

    def test_identifies_item_types(self, source_dir):
        items = scan_source(str(source_dir))
        by_name = {item.name: item for item in items}
        assert by_name["report.txt"].item_type == "file"
        assert by_name["my-project"].item_type == "folder"
        assert by_name["archive.zip"].item_type == "zip"

    def test_text_file_has_preview(self, source_dir):
        items = scan_source(str(source_dir))
        by_name = {item.name: item for item in items}
        assert by_name["report.txt"].content_preview == "Q4 Financial Report"
        assert by_name["data.csv"].content_preview == "name,age\nAlice,30"

    def test_binary_file_no_preview(self, source_dir):
        items = scan_source(str(source_dir))
        by_name = {item.name: item for item in items}
        assert by_name["image.png"].content_preview is None

    def test_zip_has_contents_preview(self, source_dir):
        items = scan_source(str(source_dir))
        by_name = {item.name: item for item in items}
        preview = by_name["archive.zip"].content_preview
        assert "file1.txt" in preview
        assert "file2.txt" in preview

    def test_file_sizes_are_positive(self, source_dir):
        items = scan_source(str(source_dir))
        for item in items:
            assert item.size_bytes >= 0

    def test_extensions(self, source_dir):
        items = scan_source(str(source_dir))
        by_name = {item.name: item for item in items}
        assert by_name["report.txt"].extension == ".txt"
        assert by_name["data.csv"].extension == ".csv"
        assert by_name["my-project"].extension == ""

    def test_invalid_path_returns_empty(self):
        items = scan_source("/nonexistent/path")
        assert items == []

    def test_empty_dir(self, tmp_path):
        items = scan_source(str(tmp_path))
        assert items == []

    def test_size_human_property(self):
        item = FileItem(name="test", path="/test", extension=".txt",
                        size_bytes=1536, item_type="file")
        assert "KB" in item.size_human

        big = FileItem(name="test", path="/test", extension=".txt",
                       size_bytes=2_500_000, item_type="file")
        assert "MB" in big.size_human

    def test_icon_property(self):
        file_item = FileItem(name="a", path="/a", extension=".txt",
                             size_bytes=0, item_type="file")
        folder_item = FileItem(name="b", path="/b", extension="",
                               size_bytes=0, item_type="folder")
        zip_item = FileItem(name="c", path="/c", extension=".zip",
                            size_bytes=0, item_type="zip")
        assert file_item.icon != folder_item.icon
        assert folder_item.icon != zip_item.icon


class TestScanDestination:
    def test_returns_all_subfolders(self, dest_dir):
        folders = scan_destination(str(dest_dir))
        assert "Documents" in folders
        assert "Documents/Work" in folders
        assert "Documents/Personal" in folders
        assert "Projects/Archive" in folders
        assert "Photos" in folders

    def test_invalid_path_returns_empty(self):
        folders = scan_destination("/nonexistent/path")
        assert folders == []

    def test_empty_dir(self, tmp_path):
        folders = scan_destination(str(tmp_path))
        assert folders == []

    def test_skips_hidden_folders(self, tmp_path):
        (tmp_path / ".git").mkdir()
        (tmp_path / "Visible").mkdir()
        folders = scan_destination(str(tmp_path))
        assert "Visible" in folders
        assert ".git" not in folders
