# File Organizer

An AI-powered tool that suggests where your messy files should go. Point it at a source folder (like Downloads) and a destination folder (your organized folder structure), and it uses Claude to categorize each file.

No files are moved until you approve. Originals are copied, never deleted, unless you explicitly choose to.

## How It Works

1. Set your **source folder** (where the messy files are)
2. Set your **destination folder** (your organized folder structure)
3. Click **Scan & Analyze** — AI reads file names, types, and content previews to suggest destinations
4. Review suggestions in a table — adjust any you disagree with
5. Approve and copy

## Setup

### Prerequisites

- Python 3.9 or higher
- An [Anthropic API key](https://console.anthropic.com) (requires account with credits)

### Install

```bash
git clone https://github.com/joshuajong/file-organizer.git
cd file-organizer
pip install -r requirements.txt
```

### Run

```bash
python -m streamlit run app.py
```

This opens the app in your browser. Enter your API key in the sidebar (it's saved locally so you only enter it once).

## Features

- **AI-powered categorization** — uses Claude to suggest destinations based on file names, types, and content
- **Safe by default** — files are copied, never moved. Nothing happens until you approve
- **Batch actions** — auto-select high confidence suggestions, select all, or pick individually
- **Editable destinations** — change any suggestion via dropdown before approving
- **Conflict handling** — if a file already exists at the destination, it's renamed with a `_1` suffix
- **Undo** — remove all copied files from the destination with one click
- **Delete originals** — optionally remove source files after copying (with confirmation)
- **Restore** — if you deleted originals, restore them from the destination
- **Cost tracking** — shows the API cost of each analysis run
- **Saved API key** — entered once, stored locally at `~/.file-organizer/config.json`

## Project Structure

```
file-organizer/
├── app.py              # Streamlit UI and session state management
├── scanner.py          # File scanning and metadata extraction
├── categorizer.py      # Claude API integration
├── file_ops.py         # Copy, undo, delete, and restore operations
├── requirements.txt
└── tests/
    ├── test_scanner.py
    ├── test_file_ops.py
    ├── test_categorizer.py
    ├── test_app.py
    └── test_flow_permutations.py
```

## Running Tests

```bash
python -m pytest tests/ -v
```

To run the integration test that calls the real Claude API:

```bash
ANTHROPIC_API_KEY=your-key python -m pytest tests/test_app.py -v
```
