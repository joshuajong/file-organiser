import json
import streamlit as st
from pathlib import Path
from scanner import scan_source, scan_destination
from categorizer import categorize_files
from file_ops import execute_operations, undo_operations, delete_sources, restore_to_source

# --- Persistent API Key ---
CONFIG_DIR = Path.home() / ".file-organizer"
CONFIG_FILE = CONFIG_DIR / "config.json"


def load_saved_api_key() -> str:
    try:
        if CONFIG_FILE.exists():
            data = json.loads(CONFIG_FILE.read_text())
            return data.get("api_key", "")
    except (json.JSONDecodeError, OSError):
        pass
    return ""


def save_api_key(key: str):
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps({"api_key": key}))
    except OSError:
        pass

# --- Page Config ---
st.set_page_config(page_title="File Organizer", page_icon="\U0001F4C2", layout="wide")

# Hide the "Press Enter to apply" hint on text inputs
st.markdown(
    "<style>div[data-testid='InputInstructions'] { display: none; }</style>",
    unsafe_allow_html=True,
)

# --- Session State Defaults ---
DEFAULTS = {
    "step": "input",
    "source_path": str(Path.home() / "Downloads"),
    "dest_path": "",
    "api_key": load_saved_api_key(),
    "usage": None,
    "scanned_files": [],
    "dest_folders": [],
    "suggestions": [],
    "selections": {},       # file_name -> bool (checkbox state)
    "edited_paths": {},     # file_name -> str (user-edited destination)
    "results": [],
    "undo_paths": [],
    "error": None,
}

for key, default in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default

# Pre-fill widget keys with saved values so they survive page refresh
if "_api_key_input" not in st.session_state and st.session_state.api_key:
    st.session_state._api_key_input = st.session_state.api_key


# --- Sidebar ---
with st.sidebar:
    st.title("\U0001F4C2 File Organizer")
    st.markdown("---")

    def _update_api_key():
        key = st.session_state._api_key_input
        st.session_state.api_key = key
        save_api_key(key)

    st.text_input(
        "Anthropic API Key",
        type="password",
        key="_api_key_input",
        on_change=_update_api_key,
        help="Your Claude API key. Saved locally so you only enter it once.",
    )

    st.markdown("---")

    def _update_source():
        val = st.session_state._source_input
        st.session_state.source_path = str(Path(val).expanduser()) if val else ""

    def _update_dest():
        val = st.session_state._dest_input
        st.session_state.dest_path = str(Path(val).expanduser()) if val else ""

    st.text_input(
        "Source folder",
        value=st.session_state.source_path,
        key="_source_input",
        on_change=_update_source,
        help="Folder containing files to organize (e.g. ~/Downloads)",
    )

    st.text_input(
        "Destination folder",
        value=st.session_state.dest_path,
        key="_dest_input",
        on_change=_update_dest,
        help="Folder with your organized folder structure",
    )

    st.markdown("---")

    # Scan button
    scan_clicked = st.button("\U0001F50D Scan & Analyze", use_container_width=True, type="primary")

    if st.session_state.step in ("review", "done"):
        if st.button("\U0001F504 Start Over", use_container_width=True):
            keep_keys = {"api_key", "source_path", "dest_path"}
            for key in list(st.session_state.keys()):
                if key not in keep_keys and not key.startswith("_"):
                    del st.session_state[key]
            for key, default in DEFAULTS.items():
                if key not in keep_keys:
                    st.session_state[key] = default
            st.rerun()


# --- Validation & Scanning ---
if scan_clicked:
    # Validate inputs
    if not st.session_state.api_key:
        st.session_state.error = "Please enter your Anthropic API key."
    elif not Path(st.session_state.source_path).is_dir():
        st.session_state.error = f"Source folder not found: {st.session_state.source_path}"
    elif not st.session_state.dest_path or not Path(st.session_state.dest_path).is_dir():
        st.session_state.error = f"Destination folder not found: {st.session_state.dest_path}"
    else:
        st.session_state.error = None
        st.session_state.step = "scanning"
    st.rerun()


# --- Main Content ---

# Show errors
if st.session_state.error:
    st.error(st.session_state.error)

# Step: Input
if st.session_state.step == "input":
    st.header("Welcome to File Organizer")
    st.markdown("""
**How it works:**
1. Enter your **Anthropic API key** in the sidebar
2. Set the **source folder** (where your messy files are)
3. Set the **destination folder** (where your organized folders are)
4. Click **Scan & Analyze** — AI will suggest where each file should go
5. Review the suggestions, adjust if needed, then approve

No files are moved until you explicitly approve. Originals are never deleted — files are **copied** to the destination.
    """)

# Step: Scanning
elif st.session_state.step == "scanning":
    with st.spinner("Scanning source folder..."):
        files = scan_source(st.session_state.source_path)
        st.session_state.scanned_files = files

    if not files:
        st.session_state.error = "No files found in source folder."
        st.session_state.step = "input"
        st.rerun()

    with st.spinner("Scanning destination folder structure..."):
        folders = scan_destination(st.session_state.dest_path)
        st.session_state.dest_folders = folders

    if not folders:
        st.session_state.error = "No subfolders found in destination folder. Create some folders first."
        st.session_state.step = "input"
        st.rerun()

    with st.spinner(f"Analyzing {len(files)} items with AI..."):
        try:
            suggestions, usage = categorize_files(
                api_key=st.session_state.api_key,
                files=files,
                dest_folders=folders,
                dest_root=st.session_state.dest_path,
            )
            st.session_state.suggestions = suggestions
            st.session_state.usage = usage
            st.session_state.selections = {s.file_name: False for s in suggestions}
            st.session_state.edited_paths = {s.file_name: s.suggested_path for s in suggestions}
        except Exception as e:
            st.session_state.error = f"AI analysis failed: {e}"
            st.session_state.step = "input"
            st.rerun()

    st.session_state.step = "review"
    st.rerun()

# Step: Review
elif st.session_state.step == "review":
    suggestions = st.session_state.suggestions
    files_by_name = {f.name: f for f in st.session_state.scanned_files}
    dest_folders = st.session_state.dest_folders

    # Summary
    high = sum(1 for s in suggestions if s.confidence == "high")
    medium = sum(1 for s in suggestions if s.confidence == "medium")
    low = sum(1 for s in suggestions if s.confidence == "low")

    st.header(f"Review Suggestions ({len(suggestions)} items)")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("High Confidence", high)
    col2.metric("Medium Confidence", medium)
    col3.metric("Low Confidence", low)
    usage = st.session_state.usage
    if usage:
        col4.metric("API Cost", usage.cost_display)

    st.markdown("---")

    # Batch actions
    bcol1, bcol2, bcol3, bcol4 = st.columns(4)

    with bcol1:
        if st.button("\u2705 Auto-select High Confidence", use_container_width=True):
            for s in suggestions:
                if s.confidence == "high":
                    st.session_state.selections[s.file_name] = True
            st.rerun()

    with bcol2:
        if st.button("\u2611\uFE0F Select All", use_container_width=True):
            for s in suggestions:
                st.session_state.selections[s.file_name] = True
            st.rerun()

    with bcol3:
        if st.button("\u2B1C Deselect All", use_container_width=True):
            for s in suggestions:
                st.session_state.selections[s.file_name] = False
            st.rerun()

    with bcol4:
        selected_count = sum(1 for v in st.session_state.selections.values() if v)
        if st.button(
            f"\U0001F4E4 Copy {selected_count} Selected",
            use_container_width=True,
            type="primary",
            disabled=selected_count == 0,
        ):
            st.session_state.step = "executing"
            st.rerun()

    st.markdown("---")

    # Confidence color mapping
    confidence_colors = {"high": "\U0001F7E2", "medium": "\U0001F7E1", "low": "\U0001F534"}

    # Build dropdown options: existing folders + any AI-suggested new paths
    all_paths = set(dest_folders)
    for s in suggestions:
        all_paths.add(s.suggested_path)
    dropdown_options = sorted(all_paths)

    # Table header
    header_cols = st.columns([0.5, 0.5, 3, 1, 3, 1, 3])
    header_cols[0].markdown("**Sel**")
    header_cols[1].markdown("**Type**")
    header_cols[2].markdown("**File Name**")
    header_cols[3].markdown("**Size**")
    header_cols[4].markdown("**Destination**")
    header_cols[5].markdown("**Conf.**")
    header_cols[6].markdown("**Reasoning**")

    # Rows
    for i, s in enumerate(suggestions):
        file_item = files_by_name.get(s.file_name)
        if not file_item:
            continue

        cols = st.columns([0.5, 0.5, 3, 1, 3, 1, 3])

        with cols[0]:
            checked = st.checkbox(
                "sel",
                value=st.session_state.selections.get(s.file_name, False),
                key=f"sel_{i}",
                label_visibility="collapsed",
            )
            st.session_state.selections[s.file_name] = checked

        with cols[1]:
            st.write(file_item.icon)

        with cols[2]:
            st.write(file_item.name)

        with cols[3]:
            st.write(file_item.size_human)

        with cols[4]:
            # Find index of current suggestion in dropdown
            current_path = st.session_state.edited_paths.get(s.file_name, s.suggested_path)
            if current_path in dropdown_options:
                default_idx = dropdown_options.index(current_path)
            else:
                dropdown_options.append(current_path)
                dropdown_options.sort()
                default_idx = dropdown_options.index(current_path)

            selected_path = st.selectbox(
                "dest",
                options=dropdown_options,
                index=default_idx,
                key=f"dest_{i}",
                label_visibility="collapsed",
            )
            st.session_state.edited_paths[s.file_name] = selected_path

        with cols[5]:
            st.write(confidence_colors.get(s.confidence, "\u26AA"))

        with cols[6]:
            st.caption(s.reasoning)

# Step: Executing
elif st.session_state.step == "executing":
    files_by_name = {f.name: f for f in st.session_state.scanned_files}

    # Build operations list from selected files
    operations = []
    for s in st.session_state.suggestions:
        if st.session_state.selections.get(s.file_name, False):
            file_item = files_by_name.get(s.file_name)
            if file_item:
                operations.append({
                    "source_path": file_item.path,
                    "dest_folder": st.session_state.edited_paths.get(s.file_name, s.suggested_path),
                    "item_type": file_item.item_type,
                })

    with st.spinner(f"Copying {len(operations)} items..."):
        results, undo_paths = execute_operations(operations, st.session_state.dest_path)
        st.session_state.results = results
        st.session_state.undo_paths = undo_paths

    st.session_state.step = "done"
    st.rerun()

# Step: Done
elif st.session_state.step == "done":
    results = st.session_state.results
    successes = [r for r in results if r.success]
    failures = [r for r in results if not r.success]

    st.header("Done!")

    col1, col2 = st.columns(2)
    col1.metric("\u2705 Copied", len(successes))
    col2.metric("\u274C Errors", len(failures))

    if successes:
        st.subheader("Copied Files")
        for r in successes:
            st.write(f"**{r.file_name}** \u2192 `{r.dest_path}`")

    if failures:
        st.subheader("Errors")
        for r in failures:
            st.error(f"**{r.file_name}**: {r.error}")

    st.markdown("---")

    col_undo, col_delete = st.columns(2)

    with col_undo:
        if st.session_state.undo_paths and not st.session_state.get("undo_done"):
            if st.button("\u21A9\uFE0F Undo All Copies", use_container_width=True):
                st.session_state.confirm_undo = True

    with col_delete:
        if successes and not st.session_state.get("sources_deleted"):
            if st.button("\U0001F5D1\uFE0F Delete Originals from Source", use_container_width=True):
                st.session_state.confirm_delete = True

    # Undo confirmation
    if st.session_state.get("confirm_undo") and not st.session_state.get("undo_done"):
        st.warning(f"**Are you sure?** This will delete {len(st.session_state.undo_paths)} copied file(s) from the destination.")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("\u2705 Yes, undo copies", use_container_width=True, type="primary"):
                errors = undo_operations(st.session_state.undo_paths)
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    st.success("All copies have been undone.")
                st.session_state.undo_paths = []
                st.session_state.undo_done = True
                st.session_state.confirm_undo = False
                st.rerun()
        with c2:
            if st.button("\u274C Cancel undo", use_container_width=True):
                st.session_state.confirm_undo = False
                st.rerun()

    if st.session_state.get("undo_done"):
        st.info("All copies have been undone.")

    # Delete confirmation
    if st.session_state.get("confirm_delete") and not st.session_state.get("sources_deleted"):
        st.error("**Are you sure? This cannot be undone.** This will permanently delete the original files from the source folder.")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("\u2705 Yes, permanently delete originals", use_container_width=True, type="primary"):
                source_paths = [r.source_path for r in successes]
                errors = delete_sources(source_paths)
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    st.success("Original files deleted from source.")
                st.session_state.sources_deleted = True
                st.session_state.confirm_delete = False
                st.rerun()
        with c2:
            if st.button("\u274C Cancel delete", use_container_width=True):
                st.session_state.confirm_delete = False
                st.rerun()

    if st.session_state.get("sources_deleted") and not st.session_state.get("sources_restored"):
        st.info("Original files have been deleted from source.")
        if st.button("\u21A9\uFE0F Restore Originals Back to Source", use_container_width=False):
            st.session_state.confirm_restore = True

    if st.session_state.get("confirm_restore") and not st.session_state.get("sources_restored"):
        st.warning("**This will copy files from the destination back to the source folder.**")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("\u2705 Yes, restore to source", use_container_width=True, type="primary"):
                restore_ops = [
                    {"dest_path": r.dest_path, "source_path": r.source_path}
                    for r in successes
                ]
                errors = restore_to_source(restore_ops)
                if errors:
                    for e in errors:
                        st.error(e)
                else:
                    st.success("All files restored to source.")
                st.session_state.sources_restored = True
                st.session_state.confirm_restore = False
                st.rerun()
        with c2:
            if st.button("\u274C Cancel restore", use_container_width=True):
                st.session_state.confirm_restore = False
                st.rerun()

    if st.session_state.get("sources_restored"):
        st.success("Original files have been restored to source.")
