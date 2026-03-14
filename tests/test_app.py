"""
Streamlit app UI tests using AppTest.

These test the full Streamlit app flow without needing a browser.
"""
import os
import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest


@pytest.fixture
def test_dirs(tmp_path):
    """Create test source and destination directories."""
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    source.mkdir()
    dest.mkdir()

    # Source files
    (source / "report.txt").write_text("Q4 Financial Report")
    (source / "notes.md").write_text("Sprint planning notes")

    # Destination structure
    (dest / "Documents" / "Work").mkdir(parents=True)
    (dest / "Documents" / "Personal").mkdir(parents=True)

    return source, dest


class TestAppInitialState:
    def test_app_loads(self):
        at = AppTest.from_file("app.py", default_timeout=10)
        at.run()
        assert not at.exception

    def test_shows_welcome_header(self):
        at = AppTest.from_file("app.py", default_timeout=10)
        at.run()
        assert any("Welcome" in h.value for h in at.header)


class TestValidation:
    def test_error_without_api_key(self, test_dirs):
        source, dest = test_dirs
        at = AppTest.from_file("app.py", default_timeout=10)
        at.run()

        # Set paths but no API key
        at.session_state.source_path = str(source)
        at.session_state.dest_path = str(dest)
        at.session_state.api_key = ""

        # Click scan
        scan_btn = [b for b in at.sidebar.button if "Scan" in b.label]
        if scan_btn:
            scan_btn[0].click()
            at.run()
            assert any("API key" in e.value for e in at.error)

    def test_error_with_invalid_source(self, test_dirs):
        _, dest = test_dirs
        at = AppTest.from_file("app.py", default_timeout=10)
        at.run()

        at.session_state.anthropic_key = "test-key"
        at.session_state.source_path = "/nonexistent/path"
        at.session_state.dest_path = str(dest)

        scan_btn = [b for b in at.sidebar.button if "Scan" in b.label]
        if scan_btn:
            scan_btn[0].click()
            at.run()
            assert any("not found" in e.value.lower() for e in at.error)


class TestReviewFlow:
    @pytest.mark.skipif(
        not os.environ.get("ANTHROPIC_API_KEY"),
        reason="Requires ANTHROPIC_API_KEY env var (integration test)",
    )
    def test_shows_review_after_scan(self, test_dirs):
        """Integration test: requires a real API key to test the full scan flow."""
        source, dest = test_dirs
        api_key = os.environ["ANTHROPIC_API_KEY"]

        at = AppTest.from_file("app.py", default_timeout=30)
        at.session_state.api_key = api_key
        at.session_state.source_path = str(source)
        at.session_state.dest_path = str(dest)
        at.run()

        at.session_state.step = "scanning"
        at.run()

        assert at.session_state.step == "review"
        assert len(at.session_state.suggestions) == 2
        assert at.session_state.usage is not None
        assert at.session_state.usage.input_tokens > 0


class TestStartOver:
    def test_resets_state(self):
        at = AppTest.from_file("app.py", default_timeout=10)
        at.run()

        # Set some state as if we completed a flow
        at.session_state.step = "done"
        at.session_state.sources_deleted = True
        at.session_state.undo_done = True
        at.session_state.results = []
        at.session_state.undo_paths = []
        at.run()

        # Click start over
        start_btn = [b for b in at.sidebar.button if "Start Over" in b.label]
        if start_btn:
            start_btn[0].click()
            at.run()
            assert at.session_state.step == "input"
            # These keys should be deleted after reset
            has_sources_deleted = True
            try:
                _ = at.session_state.sources_deleted
            except (AttributeError, KeyError):
                has_sources_deleted = False
            assert not has_sources_deleted
