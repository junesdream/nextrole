"""Skill gap & plan page, Context7 part: learning resources per plan step."""
import time

import streamlit as st

from nextrole import config
from nextrole.integrations.context7 import fetch_snippet, find_resources, library_labels
from nextrole.limits import check_request
from nextrole.text_utils import shorten_preview
from nextrole.tools.learning_plan import PlanStep, add_resource


def step_resources(i: int, step: PlanStep) -> None:
    """Accepted resources of a step, plus Context7: search -> choose a library -> "Add to plan"."""
    if step.resources:
        st.markdown("**Resources:** " + " · ".join(f"[{r['title']}]({r['url']})" for r in step.resources))

    # Proposals and excerpts survive reruns (radio choice, link text); key = step number + skill
    proposals = st.session_state.setdefault("context7_proposals", {})
    key = f"{i}:{step.skill}"
    added = st.session_state.get("context7_added", {}).pop(key, None)
    if added:
        st.success(f"Added '{added}' to Resources above.")
    if st.button("Find learning resources (Context7)", key=f"c7_find_{key}"):
        # Mapping the skill to a library is an LLM call -> same limits as other requests
        ok, reason = check_request(
            st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time()
        )
        if not ok:
            st.warning(reason)
        else:
            with st.spinner(f"Searching Context7 for '{step.skill}'..."):
                proposals[key] = find_resources(
                    step.skill, run_config={"callbacks": [st.session_state["usage"]]}
                )

    proposal = proposals.get(key)
    if proposal is None:
        return
    if proposal.status == "error":
        st.error(f"Could not load resources: {proposal.error} The plan is unchanged.")
        return
    if proposal.status in ("not_applicable", "not_found"):
        st.info(f"{proposal.message} The plan is unchanged.")
        return

    with st.container(border=True):
        by_id = {c.library_id: c for c in proposal.candidates}
        labels = library_labels(proposal.candidates)
        chosen = by_id[st.radio(
            f"Context7 libraries for **{proposal.library_name}**",
            list(labels),
            # No URL: in a radio label it looks like a link but only selects the option
            format_func=labels.get,
            key=f"c7_choice_{key}",
        )]
        st.markdown(f"[Open {chosen.title} on Context7]({chosen.url})")

        # Only the chosen library is fetched (once per library)
        snippets = st.session_state.setdefault("context7_snippets", {})
        if chosen.library_id not in snippets:
            with st.spinner(f"Loading {chosen.title} docs..."):
                snippets[chosen.library_id] = fetch_snippet(chosen, step.skill)
        docs = snippets[chosen.library_id]
        if docs.error:
            st.warning(f"Could not load the docs excerpt: {docs.error}")
        elif docs.snippet:
            # context7.plain_text already cut it hard at CONTEXT7_SNIPPET_CHARS: one char less marks such a
            # cut text as shortened, so it ends at a whole word with "…"
            st.text(shorten_preview(docs.snippet, config.CONTEXT7_SNIPPET_CHARS - 1)[0])

        title = st.text_input(
            "Link text", value=f"{chosen.title} docs", key=f"c7_title_{key}_{chosen.library_id}"
        )
        if st.button("Add to plan", key=f"c7_add_{key}"):
            resource = {"title": title.strip() or chosen.title, "url": chosen.url, "library": chosen.title}
            if add_resource(step, resource):
                # Close the panel; the next run shows the new resource above and a short confirmation
                proposals.pop(key, None)
                st.session_state.setdefault("context7_added", {})[key] = resource["title"]
                st.rerun()
            st.info("This resource is already in the plan.")
