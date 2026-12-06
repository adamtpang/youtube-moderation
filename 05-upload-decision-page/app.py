"""The upload decision page: what a Trust & Safety reviewer sees for one upload.

    streamlit run app.py

Upload a video. The page builds its evidence pack (stage 02), runs the upload decision script
(stage 03, unchanged, traced to LangSmith) and shows one decision with timestamped findings.
An answer that didn't pass validation shows no decision label at all: it goes to a person.
"""

from pathlib import Path

import streamlit as st

import core

st.set_page_config(page_title="Upload decision", page_icon="🎬", layout="centered")

st.markdown("""
<style>
.decision {font-size: 2.6rem !important; font-weight: 800; letter-spacing: .04em; line-height: 1.15; margin: 0 0 .4rem 0;}
.allow {color: #1a7f37;} .restrict {color: #b25e00;} .remove {color: #c62828;} .routed {color: #5b5bd6;}
.pill {display: inline-block; padding: .15rem .6rem; border-radius: 999px; font-size: .85rem;
       font-weight: 700; vertical-align: middle; margin-left: .6rem;}
.age {background: #b25e00; color: #fff;}
.window {font-family: ui-monospace, Consolas, monospace; font-size: 1.25rem; font-weight: 700;}
.rule {font-family: ui-monospace, Consolas, monospace; font-weight: 700; background: rgba(128,128,128,.18);
       padding: .1rem .45rem; border-radius: 6px;}
</style>
""", unsafe_allow_html=True)

st.title("Upload decision")
st.caption("One upload, one call: allow, restrict or remove, with the moment and the rule behind every finding.")

# ---------- pick the upload ----------

source = st.radio("Clip", ["Upload a video", "A clip that already has an evidence pack"], horizontal=True,
                  label_visibility="collapsed")
upload, saved = None, None
if source == "Upload a video":
    upload = st.file_uploader("Video file", type=["mp4", "mov", "mkv", "webm", "avi"])
else:
    clips = core.saved_clips()
    saved = st.selectbox("Clip", clips) if clips else None
    if not clips:
        st.info("No packs found in 02-evidence-packs/packs. Upload a video instead.")

go = st.button("Decide this upload", type="primary", disabled=not (upload or saved))

if go:
    st.session_state.pop("result", None)
    core.load_env()
    # The reviewer always sees that the page is working: sampling frames and transcribing a long
    # clip takes minutes, and so can the Gemini call.
    with st.status("Working on this upload…", expanded=True) as status:
        try:
            if upload:
                st.write("Sampling a frame every 2 seconds and transcribing the audio…")
                clip_id, packs = core.pack_from_upload(upload.name, upload.getvalue())
            else:
                clip_id, packs = saved, core.SAVED_PACKS
                st.write("Evidence pack found.")
            pack = core.load_pack(packs / clip_id / "pack.json")
            st.write(f"Pack ready: {len(pack.frames)} frames, {len(pack.words)} words, {core.hhmmss(pack.duration)} long.")
            st.write("Asking Gemini, then checking every finding against the pack…")
            outcome, url = core.decide_upload(clip_id, packs)
            st.session_state["result"] = core.to_view(outcome, packs / clip_id, url)
            status.update(label="Done", state="complete", expanded=False)
        except Exception as e:      # the page never goes blank: a failure is shown, not swallowed
            status.update(label="This upload could not be processed", state="error")
            st.error(f"{type(e).__name__}: {e}")

# ---------- show the decision ----------

view = st.session_state.get("result")
if view:
    st.divider()
    validated = view["validation_status"] == "validated"

    if validated:
        marker = '<span class="pill age">Age restricted</span>' if view["age_restricted"] else ""
        st.markdown(f'<div class="decision {view["decision"]}">{view["decision"].upper()}{marker}</div>',
                    unsafe_allow_html=True)
        if view["summary"]:
            st.write(view["summary"])
    else:
        # No decision label anywhere: this answer did not pass validation.
        st.markdown('<div class="decision routed">ROUTED TO HUMAN REVIEW</div>', unsafe_allow_html=True)
        st.write("This upload has no decision. It did not pass validation, so a person decides.")

    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**Upload**  \n{view['clip_id']}")
    c2.markdown(f"**validation_status**  \n`{view['validation_status']}`")
    if view["langsmith_trace_url"]:
        c3.markdown(f"**LangSmith trace**  \n[Open the call]({view['langsmith_trace_url']})")
    else:
        c3.markdown("**LangSmith trace**  \nnot available")

    if view["model"]:
        st.caption(f"Model: {view['model']}")

    if not validated:
        st.subheader("Why it was routed")
        for r in view["review_reasons"]:
            st.markdown(f"- {r}")
    else:
        problems = core.missing_fields(view)
        if problems:
            st.error("A finding is incomplete: " + "; ".join(problems))
        st.subheader(f"Findings ({len(view['findings'])})")
        if not view["findings"]:
            st.write("No rule matched, so there is no harmful moment to point at.")
        for i, f in enumerate(view["findings"], 1):
            with st.container(border=True):
                st.markdown(f'<span class="window">{f["harm_window"]}</span> &nbsp; '
                            f'<span class="rule">{f["rule_id"]}</span> &nbsp; {f["rule_name"]}',
                            unsafe_allow_html=True)
                st.markdown(f"**Why:** {f['rationale']}")
                if f["shows"]:
                    st.markdown(f"**What is shown:** {f['shows']}")
                if f["transcript_line"]:
                    st.markdown(f"**Transcript line:** \"{f['transcript_line']}\"")
                if f["frames"]:
                    cols = st.columns(min(len(f["frames"]), 4))
                    for col, path in zip(cols, f["frames"][:4]):
                        name = Path(path).name          # CLIP-007_t0100s.jpg is 100 seconds in
                        at = core.hhmmss(int(name.rsplit("_t", 1)[1][:4]))
                        col.image(path, caption=f"{at}  ({name})", use_container_width=True)
                elif f["frame_names"]:
                    st.caption("Frames: " + ", ".join(f["frame_names"]))
