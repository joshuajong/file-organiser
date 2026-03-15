import streamlit as st
import pandas as pd
from activity_log import read_log, clear_log, LOG_FILE

st.set_page_config(page_title="Activity Log", page_icon="\U0001F4CB", layout="wide")

st.header("\U0001F4CB Activity Log")

log_data = read_log()

if not log_data:
    st.info("No activity recorded yet. Organize some files first!")
else:
    df = pd.DataFrame(log_data)

    # Summary stats
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Actions", len(df))
    col2.metric("Files Copied", len(df[df["action"] == "copy"]))
    col3.metric("Undos", len(df[df["action"] == "undo"]))
    col4.metric("Errors", len(df[df["status"] == "error"]))

    st.markdown("---")

    # Filters
    fcol1, fcol2, fcol3 = st.columns(3)
    with fcol1:
        action_filter = st.multiselect(
            "Filter by action",
            options=df["action"].unique().tolist(),
            default=df["action"].unique().tolist(),
        )
    with fcol2:
        status_filter = st.multiselect(
            "Filter by status",
            options=df["status"].unique().tolist(),
            default=df["status"].unique().tolist(),
        )
    with fcol3:
        search = st.text_input("Search file name")

    # Apply filters
    filtered = df[
        df["action"].isin(action_filter) &
        df["status"].isin(status_filter)
    ]
    if search:
        filtered = filtered[filtered["file_name"].str.contains(search, case=False, na=False)]

    # Display
    st.dataframe(
        filtered.sort_values("timestamp", ascending=False),
        use_container_width=True,
        hide_index=True,
        column_config={
            "timestamp": st.column_config.TextColumn("Time", width="medium"),
            "action": st.column_config.TextColumn("Action", width="small"),
            "file_name": st.column_config.TextColumn("File", width="medium"),
            "source_path": st.column_config.TextColumn("Source", width="large"),
            "dest_path": st.column_config.TextColumn("Destination", width="large"),
            "model": st.column_config.TextColumn("Model", width="small"),
            "confidence": st.column_config.TextColumn("Conf.", width="small"),
            "status": st.column_config.TextColumn("Status", width="small"),
            "error": st.column_config.TextColumn("Error", width="medium"),
        },
    )

    st.markdown("---")

    col_info, col_clear = st.columns([3, 1])
    with col_info:
        st.caption(f"Log file: `{LOG_FILE}` | Max 10,000 entries (oldest trimmed automatically)")
    with col_clear:
        if st.button("\U0001F5D1\uFE0F Clear Log", use_container_width=True):
            st.session_state._confirm_clear_log = True

    if st.session_state.get("_confirm_clear_log"):
        st.warning("**Are you sure?** This will delete all log history.")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("\u2705 Yes, clear log", use_container_width=True, type="primary"):
                clear_log()
                st.session_state._confirm_clear_log = False
                st.rerun()
        with c2:
            if st.button("\u274C Cancel", use_container_width=True):
                st.session_state._confirm_clear_log = False
                st.rerun()
