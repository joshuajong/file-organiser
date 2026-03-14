import pytest
from unittest.mock import MagicMock, patch
from scanner import FileItem
from categorizer import (
    categorize_files, _build_folder_tree, _build_file_list,
    Suggestion, UsageInfo, MODELS,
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
        usage = UsageInfo(input_tokens=1000, output_tokens=500, input_price=3, output_price=15)
        expected = (1000 * 3 + 500 * 15) / 1_000_000
        assert usage.cost == pytest.approx(expected)

    def test_cost_display(self):
        usage = UsageInfo(input_tokens=1000, output_tokens=500, input_price=3, output_price=15)
        assert usage.cost_display.startswith("$")

    def test_zero_usage(self):
        usage = UsageInfo()
        assert usage.cost == 0.0


class TestModels:
    def test_has_anthropic_models(self):
        anthropic_models = [k for k, v in MODELS.items() if v["provider"] == "anthropic"]
        assert len(anthropic_models) >= 1

    def test_has_openai_models(self):
        openai_models = [k for k, v in MODELS.items() if v["provider"] == "openai"]
        assert len(openai_models) >= 1

    def test_all_models_have_required_fields(self):
        for name, config in MODELS.items():
            assert "provider" in config, f"{name} missing provider"
            assert "model" in config, f"{name} missing model"
            assert "input_price" in config, f"{name} missing input_price"
            assert "output_price" in config, f"{name} missing output_price"


class TestCategorizeFiles:
    def test_empty_files_returns_empty(self):
        suggestions, usage = categorize_files("key", [], ["Documents"], "/dest")
        assert suggestions == []
        assert usage.input_tokens == 0

    @patch("categorizer._call_anthropic")
    def test_single_batch(self, mock_call):
        mock_call.return_value = (
            [Suggestion("file.txt", "Documents", "high", "reason")],
            UsageInfo(input_tokens=100, output_tokens=50),
        )
        files = [FileItem(name="file.txt", path="/file.txt", extension=".txt",
                          size_bytes=10, item_type="file")]

        suggestions, usage = categorize_files("key", files, ["Documents"], "/dest", "Claude Sonnet 4")

        assert len(suggestions) == 1
        assert suggestions[0].file_name == "file.txt"
        assert usage.input_tokens == 100
        mock_call.assert_called_once()

    @patch("categorizer._call_anthropic")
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

        suggestions, usage = categorize_files("key", files, ["Docs"], "/dest", "Claude Sonnet 4")

        assert mock_call.call_count == 2
        assert usage.input_tokens == 200  # 100 per batch
        assert usage.output_tokens == 100

    @patch("categorizer._call_openai")
    def test_openai_model(self, mock_call):
        mock_call.return_value = (
            [Suggestion("file.txt", "Documents", "high", "reason")],
            UsageInfo(input_tokens=100, output_tokens=50),
        )
        files = [FileItem(name="file.txt", path="/file.txt", extension=".txt",
                          size_bytes=10, item_type="file")]

        suggestions, usage = categorize_files("key", files, ["Documents"], "/dest", "GPT-4o")

        assert len(suggestions) == 1
        mock_call.assert_called_once()

    @patch("categorizer._call_anthropic")
    def test_cost_uses_model_pricing(self, mock_call):
        mock_call.return_value = (
            [Suggestion("file.txt", "Documents", "high", "reason")],
            UsageInfo(input_tokens=1000, output_tokens=500),
        )
        files = [FileItem(name="file.txt", path="/file.txt", extension=".txt",
                          size_bytes=10, item_type="file")]

        _, usage = categorize_files("key", files, ["Documents"], "/dest", "Claude Sonnet 4")

        # Should use Claude Sonnet 4 pricing
        assert usage.input_price == MODELS["Claude Sonnet 4"]["input_price"]
        assert usage.output_price == MODELS["Claude Sonnet 4"]["output_price"]
        assert usage.cost > 0
