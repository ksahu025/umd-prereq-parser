"""Can I take this course? The MSML 641 prerequisite demo.

    python -m streamlit run app/demo.py
    open http://localhost:8501/?course=CMSC431&src=gold for a deep link

Runs offline. Formulas come from our gold labels, or from the model's prediction files when
they exist (see the settings below). Eligibility always comes from prereq.executor.
"""

import os

# Settings: change these with environment variables, never with code edits.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
SYSTEM = os.environ.get("PREREQ_SYSTEM", "lora_cd")
MODEL = os.environ.get("PREREQ_MODEL", "qwen2.5-coder-1.5b")
ADAPTER = os.environ.get("PREREQ_ADAPTER", f"adapters/{MODEL}__n259__s0")  # release demo-adapter-v1
GOLD = os.environ.get("PREREQ_GOLD")  # a JSONL to use instead of data/gold (tests use this)

import json  # noqa: E402
import random  # noqa: E402
import sys  # noqa: E402
from html import escape  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))  # demo_lib, under pytest too

import demo_lib as L  # noqa: E402
import streamlit as st  # noqa: E402

from prereq.eval._dsl import USING_STUB, dsl  # noqa: E402
from prereq.eval.universe import SimpleUniverse  # noqa: E402
from prereq.executor import evaluate, explain, random_transcript  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "data/catalog/courses.jsonl"
STANDING_NAMES = dict(zip(L.STANDINGS, ("Freshman", "Sophomore", "Junior", "Senior", "Graduate"),
                          strict=True))
FLAG_BOXES = {
    "PERMISSION:DEPT": "Department permission",
    "PERMISSION:INSTR": "Instructor permission",
    "OTHER:EXAM": "Exam condition met (AP or placement)",
    "OTHER:PROGRAM": "Admitted to the required program",
    "OTHER:MISC": "Other catalog condition met",
}

st.set_page_config(page_title="Can I take this course?", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(f"<style>{(Path(__file__).parent / 'style.css').read_text()}</style>",
            unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load(gold_path):
    catalog = {r["code"]: r for r in L.read_jsonl(CATALOG)}
    heldout = set(json.loads((ROOT / "data/gold/splits.json").read_text())["heldout_depts"])
    entries = L.build_entries(L.gold_rows(ROOT, gold_path), catalog, heldout)
    return catalog, entries, L.preds_by_id(ROOT, SYSTEM, MODEL)


@st.cache_resource(show_spinner=False)
def universe():
    return SimpleUniverse.from_jsonl(CATALOG)


def card(html, cls=""):
    st.markdown(f'<div class="pp-block {cls}">{html}</div>', unsafe_allow_html=True)


def heading(text, cls="pp-h2"):
    st.markdown(f'<div class="{cls}" role="heading" aria-level="2">{escape(text)}</div>',
                unsafe_allow_html=True)


# ---------- header ----------
st.markdown(
    '<div class="pp-topbar"></div><header class="pp-hero"><div class="pp-hero-inner">'
    '<div class="pp-title" role="heading" aria-level="1">Can I take this course?</div>'
    '<div class="pp-subtitle">Pick a course, mark what you\'ve taken, and see which part of the '
    'prerequisite is still in your way.</div></div>'
    '<div class="pp-credit">MSML 641, University of Maryland, Fall 2026</div></header>',
    unsafe_allow_html=True)

try:
    catalog, entries, preds = load(GOLD)
    U = universe()
except Exception as e:  # noqa: BLE001  missing or broken data must not kill the page
    card('<div class="pp-block-head">We couldn\'t load the course data.</div>'
         f'<code class="pp-code">{escape(f"{type(e).__name__}: {e}")}</code>', "pp-error")
    st.stop()

ss = st.session_state
ss.setdefault("tx", {"courses": {}, "in_progress": set(), "flags": set(), "standing": None})
ss.setdefault("seed", None)
tx = ss.tx
model_ok = bool(preds) or (ROOT / ADAPTER / "adapter_config.json").exists()
if "src" not in ss:  # first run: read the deep link
    q = st.query_params
    ss.src = "model" if q.get("src") == "model" and model_ok else "gold"
    ss.course = q.get("course") if q.get("course") in entries else None
if not model_ok:
    ss.src = "gold"


def pick(code):
    ss.course = code


# ---------- sidebar ----------
with st.sidebar:
    st.markdown("**Run details**")
    st.caption(f"{len(entries)} courses with a gold label. Parser: "
               + ("stand-in (dsl_stub)" if USING_STUB else "prereq.dsl"))
    st.caption(f"Model source: {SYSTEM}, {MODEL}, {len(preds)} predictions, adapter {ADAPTER}")
    st.toggle("Show debug panels", key="debug")

# ---------- course bar ----------
depts = sorted({e["dept"] for e in entries.values()})
pool = [c for c in L.filter_courses(entries, ss.get("f_dept"), ss.get("f_bucket"),
                                    ss.get("f_held", False))
        if ss.src == "gold" or entries[c]["id"] in preds]
if ss.get("course") and ss.course not in pool:
    pool = [ss.course, *pool]  # a deep-linked or random pick stays visible under any filter

b1, b2, b3, b4 = st.columns([6, 1.3, 2, 2.4], vertical_alignment="bottom")
b1.selectbox("Course", pool, index=None, key="course", placeholder="Search by code or title",
             format_func=lambda c: f"{c}: {entries[c]['title'] or 'title not in our catalog'}")
with b2.popover("Filters", width="stretch"):
    st.selectbox("Department", [None, *depts], key="f_dept",
                 format_func=lambda d: d or "All departments")
    st.selectbox("Difficulty", [None, "easy", "medium", "hard"], key="f_bucket",
                 format_func=lambda b: (b or "any difficulty").capitalize())
    st.toggle("Held-out departments only", key="f_held")
hard = [c for c in pool if entries[c]["bucket"] == "hard"]
b3.button("Random hard example", on_click=lambda: pick(random.choice(hard)), disabled=not hard,
          type="primary", width="stretch")
b4.radio("Formula from", ["gold", "model"], key="src", horizontal=True, disabled=not model_ok,
         format_func=lambda s: "Model" if s == "model" else "Gold label")
if not model_ok:
    b4.caption("Model is off: no adapter and no prediction file yet.")

course = ss.course
st.query_params.from_dict({"course": course, "src": ss.src} if course else {"src": ss.src})

# ---------- empty state ----------
if not course:
    heading("Start with an example")
    cols = st.columns(4)
    for col, (bucket, code) in zip(cols, L.examples(entries), strict=False):
        col.button(f"{bucket.capitalize()}: {code}", on_click=pick, args=(code,),
                   key=f"ex_{code}", width="stretch")
    st.stop()

e = entries[course]
formula, note = e["gold"], None
if ss.src == "model":
    if preds.get(e["id"]):
        formula = preds[e["id"]]
    else:
        note = "The model has no output for this sentence, so this shows our gold label."
node, err = L.parse(formula)
t = L.build_transcript(tx["courses"], tx["in_progress"], tx["flags"], tx["standing"])
sm, verdict_err, met, msgs = None, None, False, []
if node is not None:
    try:
        sm = L.statuses(node, t, U)
        met, msgs = evaluate(node, t, U), L.blockers(node, t, U)
    except Exception as ex:  # noqa: BLE001  an executor error gets a card, not a crash
        sm, verdict_err = None, f"{type(ex).__name__}: {ex}"

main, side = st.columns([7, 4], gap="large")

# ---------- main column: the sentence, the answer to it, and why ----------
with main:
    tags = [e["dept"], f"{e['bucket'].capitalize()} sentence", f"{e['split'].capitalize()} split"]
    tags += ["Held-out department"] * e["heldout"] + ["Flagged ambiguous"] * e["ambiguous"]
    sentence = L.highlight(e["text"], L.code_status(node, sm)) if sm else escape(e["text"])
    st.markdown(
        f'<div class="pp-course-head"><span class="pp-course-code-lg">{escape(course)}</span>'
        f'<span class="pp-course-title">{escape(e["title"] or "Title not in our catalog")}</span>'
        '</div><div class="pp-tags">'
        + "".join(f'<span class="pp-tag">{escape(x)}</span>' for x in tags)
        + f'</div><div class="pp-sentence">{sentence}</div>', unsafe_allow_html=True)

    if err or verdict_err:
        card('<div class="pp-block-head">We couldn\'t read this formula.</div>'
             f'<p class="pp-muted">{escape(err or verdict_err)}</p>'
             f'<code class="pp-code">{escape(formula or "")}</code>', "pp-error")
    elif met:
        card(f'<div class="pp-verdict-head">{L.ICON["check"]}'
             f"You meet the prerequisites for {escape(course)}.</div>", "pp-verdict pp-s-met")
    else:
        items = "".join(f"<li>{escape(m)}</li>" for m in msgs)
        card(f'<div class="pp-verdict-head">{L.ICON["cross"]}'
             f"{escape(L.missing_headline(len(msgs)))}</div><ul>{items}</ul>",
             "pp-verdict pp-s-missing")
    if note:
        st.caption(note)


# ---------- side column: your record ----------
def on_taken(code):
    if ss[f"tk_{code}"]:
        tx["courses"][code] = ss.get(f"gr_{code}") or "B"
    else:
        tx["courses"].pop(code, None)


def on_grade(code):
    tx["courses"][code] = ss[f"gr_{code}"]


def on_ip(code):
    (tx["in_progress"].add if ss[f"ip_{code}"] else tx["in_progress"].discard)(code)


def on_wild(choices):
    chosen = set(ss.wild_sel)
    for c in choices:
        if c in chosen:
            tx["courses"].setdefault(c, "B")
        else:
            tx["courses"].pop(c, None)


def on_flag(f):
    (tx["flags"].add if ss[f"fl_{f}"] else tx["flags"].discard)(f)


def on_standing():
    tx["standing"] = ss.standing


def load_random(step):
    ss.seed = 1 if ss.seed is None else ss.seed + step
    rt = random_transcript(random.Random(ss.seed), dsl.atoms(node), U)
    ss.tx = L.state_from_transcript(rt)


def clear():
    ss.tx = {"courses": {}, "in_progress": set(), "flags": set(), "standing": None}
    ss.seed = None


def grade_box(code, where):
    ss[f"gr_{code}"] = tx["courses"].get(code, "B")
    where.selectbox(f"Grade in {code}", L.UI_GRADES, key=f"gr_{code}", on_change=on_grade,
                    args=(code,), label_visibility="collapsed")


with side, st.container(key="pp-left"):
    heading("Your record")
    if node is None:
        st.markdown('<p class="pp-muted">There are no courses to mark until the formula '
                    "reads cleanly.</p>", unsafe_allow_html=True)
    else:
        conc = L.concurrent_codes(node)
        for code in L.course_codes(node):
            ss[f"tk_{code}"] = code in tx["courses"]
            ss[f"ip_{code}"] = code in tx["in_progress"]
            c1, c2, c3 = st.columns([5, 3, 3], vertical_alignment="center")
            title = (catalog.get(code) or {}).get("title") or "Not in our catalog"
            c1.markdown(f'<div class="pp-course"><span class="pp-course-code">{escape(code)}'
                        f'</span><span class="pp-muted">{escape(title)}</span></div>',
                        unsafe_allow_html=True)
            c2.checkbox("Taken", key=f"tk_{code}", on_change=on_taken, args=(code,))
            if code in tx["courses"]:
                grade_box(code, c3)
            elif code in conc:
                c3.checkbox("In progress", key=f"ip_{code}", on_change=on_ip, args=(code,))

        wilds = L.wild_nodes(node)
        if wilds:
            choices = sorted(set().union(*(U.wild(w["dept"], w["min_level"], w["max_level"])
                                           for w in wilds)) - set(L.course_codes(node)))
            ss.wild_sel = [c for c in choices if c in tx["courses"]]
            st.multiselect("Other courses you've taken", choices, key="wild_sel",
                           on_change=on_wild, args=(choices,),
                           format_func=lambda c: f"{c} · {(catalog.get(c) or {}).get('title', '')}",
                           placeholder="Add a course that counts toward " + ", ".join(
                               L._lower(L.english(w)) for w in wilds))
            for c in ss.wild_sel:
                w1, w2 = st.columns([8, 3], vertical_alignment="center")
                w1.markdown(f'<span class="pp-course-code">{escape(c)}</span>',
                            unsafe_allow_html=True)
                grade_box(c, w2)

        flags = L.flags_used(node)
        if flags:
            heading("Other conditions", "pp-h3")
            for f, text in FLAG_BOXES.items():
                if f in flags:
                    ss[f"fl_{f}"] = f in tx["flags"]
                    st.checkbox(text, key=f"fl_{f}", on_change=on_flag, args=(f,))
            if any(f.startswith("STANDING:") for f in flags):
                ss.standing = tx["standing"]
                st.selectbox("Class standing", [None, *L.STANDINGS], key="standing",
                             on_change=on_standing,
                             format_func=lambda s: STANDING_NAMES.get(s, "Not set"))

        r1, r2, r3 = st.columns([2, 1, 1])
        r1.button("Random transcript", on_click=load_random, args=(0,), width="stretch")
        r2.button("Another", on_click=load_random, args=(1,), disabled=ss.seed is None,
                  width="stretch")
        r3.button("Clear", on_click=clear, width="stretch")
        if ss.seed is not None:
            st.caption(f"Random transcript, seed {ss.seed}")

    chips = [f"{c} ({g})" for c, g in sorted(tx["courses"].items())]
    chips += [f"{c} (in progress)" for c in sorted(tx["in_progress"] - set(tx["courses"]))]
    chips += [FLAG_BOXES.get(f, f) for f in sorted(tx["flags"])]
    chips += [f"{STANDING_NAMES[tx['standing']]} standing"] if tx["standing"] else []
    if chips:
        st.markdown('<div class="pp-chips">' + "".join(
            f'<span class="pp-chip">{escape(c)}</span>' for c in chips) + "</div>",
            unsafe_allow_html=True)

# ---------- main column, continued: why ----------
with main:
    heading("How we read it")
    if sm:
        st.markdown(L.legend() + L.tree_html(node, sm, t), unsafe_allow_html=True)
    else:
        st.markdown('<p class="pp-muted">The clause tree appears once the formula reads '
                    "cleanly.</p>", unsafe_allow_html=True)

    if ss.get("debug"):
        with st.expander("Formula and raw output"):
            st.code(formula or "", language=None)
            st.json(node or {})
            st.json(t)
            try:
                st.json(explain(node, t, U) if node else {})
            except Exception as ex:  # noqa: BLE001
                st.caption(f"explain() failed: {ex}")

# ---------- footer ----------
source = ("Formula source: our gold label." if ss.src == "gold"
          else f"Formula source: {MODEL}, system {SYSTEM}, adapter {ADAPTER}.")
st.markdown(
    '<div class="pp-footer">A class project, not an official eligibility check. Confirm with '
    f"Testudo or your advisor.<br>{escape(source)} Runs fully offline.</div>",
    unsafe_allow_html=True)
