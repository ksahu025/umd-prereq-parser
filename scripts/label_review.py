"""Review drafted labels one sentence at a time and save the ones you accept.

    streamlit run scripts/label_review.py -- --annotator madhur

Defaults: sentences from data/interim/sentences_v1.jsonl, drafts from
data/interim/drafts_madhur.jsonl, accepted labels to data/gold/labels_madhur.jsonl. Change them with
--sentences, --drafts and --out. A draft file has one JSON object per line: {"id": ..., "draft":
"AND(...)", "note": "optional comment on a hard case"}.

For each sentence you see the text, the draft, the draft read back in English, and any warnings
from the checks. Edit the formula if it is wrong, tick "ambiguous" if the sentence has two fair
readings, and press Accept. Nothing is saved until you accept it, and accepted rows can be
reopened and changed. Each saved row keeps the draft and who wrote it, so the files show what
was drafted and what you changed. If someone other than the annotator does the reviewing, pass
--reviewer <who> (or set LABEL_REVIEWER) and every saved row says so in reviewed_by.
"""

import argparse
import os
import sys

import streamlit as st

from prereq.eval._dsl import dsl
from prereq.eval.label_checks import (
    build_row,
    check_label,
    read_jsonl,
    readback,
    save_rows,
    summarize,
)


def settings():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentences", default=os.environ.get("LABEL_SENTENCES",
                                                         "data/interim/sentences_v1.jsonl"))
    ap.add_argument("--drafts", default=os.environ.get("LABEL_DRAFTS",
                                                      "data/interim/drafts_madhur.jsonl"))
    ap.add_argument("--out", default=os.environ.get("LABEL_OUT", "data/gold/labels_madhur.jsonl"))
    ap.add_argument("--annotator", default=os.environ.get("LABEL_ANNOTATOR", "madhur"))
    ap.add_argument("--reviewer", default=os.environ.get("LABEL_REVIEWER") or None,
                    help="who is pressing Accept, if not the annotator; saved as reviewed_by")
    return ap.parse_known_args(sys.argv[1:])[0]


def load(cfg):
    sentences = {r["id"]: r for r in read_jsonl(cfg.sentences)}
    drafts = [d for d in read_jsonl(cfg.drafts) if d["id"] in sentences]
    return sentences, drafts


def save(cfg, drafts, labels):
    order = [d["id"] for d in drafts]
    rows = [labels[i] for i in order if i in labels]
    rows += [r for i, r in labels.items() if i not in set(order)]
    save_rows(cfg.out, rows)


def accept(cfg, sentences, drafts, labels, draft, key):
    formula = " ".join(st.session_state[f"f_{key}"].split())
    row = build_row(sentences[key], draft["draft"], formula, cfg.annotator,
                    ambiguous=st.session_state.get(f"a_{key}", False),
                    reviewer=cfg.reviewer)  # fmt: skip
    labels[key] = row
    save(cfg, drafts, labels)
    st.session_state.pos = min(st.session_state.pos + 1, len(drafts) - 1)


def go(pos):
    st.session_state.pos = pos


def main():
    cfg = settings()
    st.set_page_config(page_title="Review labels", layout="centered")
    sentences, drafts = load(cfg)
    if not drafts:
        st.error(f"No drafts found. Looked for {cfg.drafts}, matched against {cfg.sentences}.")
        return
    if "labels" not in st.session_state:
        st.session_state.labels = {r["id"]: r for r in read_jsonl(cfg.out)}
    if "pos" not in st.session_state:
        done = st.session_state.labels
        st.session_state.pos = next((i for i, d in enumerate(drafts) if d["id"] not in done), 0)
    labels, pos = st.session_state.labels, st.session_state.pos
    draft = drafts[pos]
    key = draft["id"]
    sentence = sentences[key]

    reviewed, edited, ambiguous, left = summarize(drafts, list(labels.values()))
    st.progress(reviewed / len(drafts), text=f"{reviewed} of {len(drafts)} reviewed, "
                f"{edited} edited, {ambiguous} ambiguous, {left} left")  # fmt: skip

    nav = st.columns(4)
    nav[0].button("Previous", on_click=go, args=(max(pos - 1, 0),), disabled=pos == 0)
    nav[1].button("Next", on_click=go, args=(min(pos + 1, len(drafts) - 1),),
                  disabled=pos == len(drafts) - 1)  # fmt: skip
    todo = next((i for i, d in enumerate(drafts) if d["id"] not in labels), None)
    nav[2].button("Next unreviewed", on_click=go, args=(todo,), disabled=todo is None)
    nav[3].caption(f"{pos + 1} / {len(drafts)}")

    saved = labels.get(key)
    st.markdown(f"**{key}** · {sentence.get('course', '')} · {sentence.get('bucket', '')}"
                + ("  ·  reviewed" if saved else ""))  # fmt: skip
    st.info(sentence["text"])
    if draft.get("note"):
        st.caption("Note on the draft: " + draft["note"])

    initial = saved["gold"] if saved else draft["draft"]
    st.session_state.setdefault(f"f_{key}", initial)
    st.session_state.setdefault(f"a_{key}", bool(saved and saved.get("ambiguous")))
    formula = st.text_area("Formula", key=f"f_{key}", height=90)
    st.checkbox("Ambiguous: the sentence has two fair readings", key=f"a_{key}")

    clean = " ".join(formula.split())
    valid = dsl.is_valid(clean)
    if valid:
        st.markdown("**What this formula says**")
        st.code(readback(clean), language=None)
    else:
        st.error("This formula does not parse.")
    for w in check_label(sentence["text"], clean):
        st.warning(w)
    if clean != draft["draft"]:
        st.caption("Draft was: " + draft["draft"])

    st.button("Accept and next", key="accept", type="primary", disabled=not valid,
              on_click=accept, args=(cfg, sentences, drafts, labels, draft, key))  # fmt: skip


main()
