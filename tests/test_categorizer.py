import pytest
from unittest.mock import MagicMock, patch
from scanner import FileItem
from categorizer import (
    categorize_files, _build_folder_tree, _build_file_list,
    Suggestion, UsageInfo,
)


class TestBuildFolderTree:
    def test_builds_tree(self):
        tree = _build_folder_tree("/dest", ["Documents", "Documents/Work", "Photos"])
        assert "/dest/" in tree
        assert "Documents/" in tree
        assert "Work/" in tree
        assert "Photos/" in tree

    def test_empty_folders(self):
        tree = _build_folder_tree("/dest", [])
        assert "/dest/" in tree


class TestBuildFileList:
    def test_builds_list(self):
        files = [
            FileItem(name="report.txt", path="/src/report.txt", extension=".txt",
                     size_bytes=100, item_type="file", content_preview="Q4 Report"),
            FileItem(name="photos/", path="/src/photos", extension="",
                     size_bytes=5000, item_type="folder"),
        ]
        result = _build_file_list(files)
        assert "report.txt" in result
        assert "Q4 Report" in result
        assert "photos/" in result

    def test_truncates_long_preview(self):
        long_preview = "x" * 500
        files = [
            FileItem(name="big.txt", path="/big.txt", extension=".txt",
                     size_bytes=100, item_type="file", content_preview=long_preview),
        ]
        result = _build_file_list(files)
        # Preview should be truncated to 300 chars in the output
        assert len(result) < 500


class TestUsageInfo:
    def test_cost_calculation(self):
        usage = UsageInfo(input_tokens=1000, output_tokens=500)
        # $3/M input + $15/M output
        expected = (1000 * 3 + 500 * 15) / 1_000_000
        assert usage.cost == pytest.approx(expected)

    def test_cost_display(self):
        usage = UsageInfo(input_tokens=1000, output_tokens=500)
        assert usage.cost_display.startswith("$")

    def test_zero_usage(self):
        usage = UsageInfo()
        assert usage.cost == 0.0


class TestCategorizeFiles:
    def test_empty_files_returns_empty(self):
        suggestions, usage = categorize_files("key", [], ["Documents"], "/dest")
        assert suggestions == []
        assert usage.input_tokens == 0

    @patch("categorizer._call_claude")
    def test_single_batch(self, mock_call):
        mock_call.return_value = (
            [Suggestion("file.txt", "Documents", "high", "reason")],
            UsageInfo(input_tokens=100, output_tokens=50),
        )
        files = [FileItem(name="file.txt", path="/file.txt", extension=".txt",
                          size_bytes=10, item_type="file")]

        suggestions, usage = categorize_files("key", files, ["Documents"], "/dest")

        assert len(suggestions) == 1
        assert suggestions[0].file_name == "file.txt"
        assert usage.input_tokens == 100
        mock_call.assert_called_once()

    @patch("categorizer._call_claude")
    def test_multiple_batches(self, mock_call):
        mock_call.return_value = (
            [Suggestion("f.txt", "Docs", "high", "reason")],
            UsageInfo(input_tokens=100, output_tokens=50),
        )
        # Create 35 files to trigger 2 batches (BATCH_SIZE=30)
        files = [
            FileItem(name=f"file_{i}.txt", path=f"/file_{i}.txt", extension=".txt",
                     size_bytes=10, item_type="file")
            for i in range(35)
        ]

        suggestions, usage = categorize_files("key", files, ["Docs"], "/dest")

        assert mock_call.call_count == 2
        assert usage.input_tokens == 200  # 100 per batch
        assert usage.output_tokens == 100

    @patch("categorizer._call_claude")
    def test_sanitizes_suggested_path(self, mock_call):
        mock_call.return_value = (
            [Suggestion("file.txt", "Documents", "high", "reason")],
            UsageInfo(),
        )
        files = [FileItem(name="file.txt", path="/file.txt", extension=".txt",
                          size_bytes=10, item_type="file")]

        suggestions, _ = categorize_files("key", files, ["Documents"], "/dest")
        # Path should not start with / or contain ..
        assert not suggestions[0].suggested_path.startswith("/")
        assert ".." not in suggestions[0].suggested_path
