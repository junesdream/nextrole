"""My memory page (logged-in users only): see, edit and delete what NextRole remembers."""
import pandas as pd
import streamlit as st

from nextrole import config, users

PREVIEW_CHARS = 80
KEY_HELP = {
    "language": f"One of: {', '.join(config.SUPPORTED_LANGUAGES.values())}",
    "answer_length": "short or detailed",
    "target_role": "e.g. Data engineer",
    "note": "Short facts for the coach, e.g. 'I can study 10 hours per week'",
    "cv": "Your CV text (saved only if you ticked 'Remember my CV')",
}


def preview(memory: users.Memory) -> str:
    if memory.key == "language":
        return config.SUPPORTED_LANGUAGES.get(memory.value, memory.value)
    text = memory.value.replace("\n", " ")
    return text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS] + "…"


user_id = st.session_state.get("user_id")
st.title("My memory")
if not user_id:
    st.info("Log in to see your memory.")
    st.stop()

st.caption(
    "What NextRole remembers about you across sessions. It is stored in the local NextRole database "
    "and used to personalise answers. The coach only saves something when you ask it to."
)

notice = st.session_state.pop("memory_notice", None)  # message from the action before the rerun
if notice:
    st.success(notice)

memories = users.list_memories(user_id)
if not memories:
    st.info("Nothing saved yet. Ask the coach e.g. 'Remember that I prefer detailed answers', "
            "tick 'Remember my CV' on the profile page, or add a preference below.")
else:
    st.dataframe(
        pd.DataFrame([
            {"Key": m.key, "Value": preview(m), "Source": m.source, "Updated": m.updated_at.replace("T", " ")[:16]}
            for m in memories
        ]),
        hide_index=True,
        width="stretch",
    )

# --- Add or edit ---
st.subheader("Add or edit")
by_key = {m.key: m for m in memories}
key = st.selectbox("Key", users.MEMORY_KEYS, format_func=lambda k: f"{k} (saved)" if k in by_key else k)
current = by_key[key].value if key in by_key else ""
if key == "language" and current:
    current = config.SUPPORTED_LANGUAGES.get(current, current)
value = st.text_area("Value", value=current, height=200 if key == "cv" else 80, help=KEY_HELP[key],
                     key=f"memory_value_{key}")
if st.button("Save", type="primary"):
    try:
        users.upsert_memory(user_id, key, value, source="memory page")
    except ValueError as e:
        st.error(str(e))
    else:
        st.session_state.pop("remember_cv", None)  # Profile page re-reads the opt-in state
        st.rerun()

# --- Delete ---
if memories:
    st.subheader("Delete")
    cols = st.columns([3, 1])
    to_delete = cols[0].selectbox("Item", memories, format_func=lambda m: f"{m.key}: {preview(m)}")
    if cols[1].button("Delete item"):
        users.delete_memory(user_id, to_delete.id)
        st.session_state.pop("remember_cv", None)
        st.rerun()

    st.subheader("Delete all my data")
    confirm = st.checkbox("I understand that all saved items, including my saved CV, are deleted for good.")
    if st.button("Delete all my data", disabled=not confirm):
        count = users.delete_all(user_id)
        st.session_state.pop("remember_cv", None)
        st.session_state["memory_notice"] = (
            f"Deleted {count} items. Your account still exists; nothing is remembered any more."
        )
        st.rerun()
