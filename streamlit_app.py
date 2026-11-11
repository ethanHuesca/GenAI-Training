from __future__ import annotations

import json
import html
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import streamlit as st

from exercise_runner import ProcessRun, discover_exercises, public_functions


ROOT = Path(__file__).resolve().parent
EXERCISE_GUIDES = {
    "exercise1": (
        "Summarize the text you paste into one sentence of up to 30 words. No database or topic restriction; this screen summarizes text rather than answering general questions.",
        "Try pasting: Our restaurant serves seasonal dishes and offers friendly service in a relaxed atmosphere.",
    ),
    "exercise2": (
        "Paste text to classify, not a question. Returns JSON with a category and subcategory. Only Reviews (positive/negative/neutral), Marketing & Promotion, Academic (history/ethics/business/geography), Sports/Leagues, and Finance & Expenses are supported.",
        "Try: The restaurant was very good and the service was great. Or: Save 20% on our new product this weekend.",
    ),
    "exercise3": (
        "Answer only from synthetic_knowledge_items.csv: company email, VPN, passwords/PINs, printers, backups, networking, Microsoft Office, and device troubleshooting. This is IT document search, not live ticket lookup or general chat.",
        "Ask: What do I need before setting up company email on my phone? Or: How do I add my company email account to a mobile device?",
    ),
    "exercise4": (
        "Answer only from the archived documents about Cleaning, Metal Music, Pets, Transformers, or World Cup topics. Unrelated or general requests such as 'what can you do' are rejected; answers are limited to what the files contain.",
        "Ask: What should a daily cleaning routine include? Or: How does positive reinforcement help with pets training?",
    ),
    "exercise5": (
        "Use tools for mock employees, ticket status, IT articles, arithmetic, temperatures in Monterrey/Mexico City/Guadalajara, and IT Helpdesk/HR Office hours.",
        "Ask: What is the status of ticket INC-12345? Or: Show employee 1001. Or: Calculate (12 + 3) * 4.",
    ),
    "exercise6": (
        "Route questions to a read-only mock SQLite database (tickets, employees, projects, clients, and skill certifications) or the Exercise 3 IT knowledge index. Only seeded business records and indexed IT articles are available, not live company data.",
        "Ask: How many open tickets does Project Phoenix have? Or: Which employee has the most open tickets? Or: What is the most urgent ticket?",
    ),
}
EXERCISE_HANDLERS = {
    "exercise1": "generate_summary",
    "exercise2": "classify_document",
    "exercise3": "answer_question",
    "exercise4": "answer_question_with_context",
    "exercise5": "answer_question",
    "exercise6": "exercise6_question",
}
TITLES = {
    "exercise1": "Text summaries",
    "exercise2": "Document classification",
    "exercise3": "Knowledge retrieval",
    "exercise4": "Multi-format retrieval",
    "exercise5": "Tools & structured output",
    "exercise6": "Database & RAG workflow",
}

st.set_page_config(page_title="Exercise Console", page_icon=":material/terminal:", layout="wide", initial_sidebar_state="expanded")
st.markdown(
    """
    <style>
    :root {
        --console-bg: #0d1117;
        --console-panel: #161b22;
        --console-border: #30363d;
        --console-text: #e6edf3;
        --console-muted: #8b949e;
        --console-link: #58a6ff;
        --console-green: #238636;
    }
    html, body, [data-testid="stApp"] {
        font-family: "Trebuchet MS", "Aptos", sans-serif;
        letter-spacing: 0;
    }
    [data-testid="stAppViewContainer"] {
        background: var(--console-bg);
        color: var(--console-text);
    }
    [data-testid="stHeader"] { background: var(--console-bg); }
    [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] { display: none; }
    [data-testid="stSidebar"] { background: var(--console-panel); border-right: 1px solid var(--console-border); }
    [data-testid="stSidebar"] { width: 245px !important; min-width: 245px !important; max-width: 245px !important; flex: 0 0 245px !important; }
    .block-container { padding-top: 3.5rem; padding-bottom: 0.2rem; max-width: 1600px; }
    h1 { font-size: 1.4rem !important; line-height: 1.2 !important; margin-bottom: 0 !important; }
    h2 { font-size: 1rem !important; }
    h3 { font-size: 1.05rem !important; }
    [data-testid="stCode"] pre { font-family: Consolas, monospace; font-size: 0.82rem; background: var(--console-bg); color: var(--console-text); }
    [data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--console-border); background: var(--console-panel); }
    [data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input { background: var(--console-bg); color: var(--console-text); border-color: var(--console-border); }
    [data-testid="stBaseButton-primary"] { background: var(--console-green); border-color: var(--console-green); color: #ffffff; }
    [data-testid="stBaseButton-primary"]:hover { background: #2ea043; border-color: #2ea043; }
    a { color: var(--console-link) !important; }
    small, [data-testid="stCaptionContainer"] { color: var(--console-muted); }
    button, input, textarea, [data-baseweb="select"] { border-radius: 5px !important; }
    .chat-row { display: flex; width: 100%; margin: 8px 0; }
    .chat-row.user { justify-content: flex-end; }
    .chat-row.assistant { justify-content: flex-start; }
    .chat-bubble { max-width: 78%; padding: 9px 13px; border-radius: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
    .chat-row.user .chat-bubble { background: #2457a6; color: #ffffff; border-bottom-right-radius: 4px; }
    .chat-row.assistant .chat-bubble { background: #21262d; color: var(--console-text); border: 1px solid var(--console-border); border-bottom-left-radius: 4px; }
    .chat-time { display: block; margin-top: 5px; color: #c7d2e0; font-size: 0.72rem; text-align: right; }
    .chat-row.assistant .chat-time { color: var(--console-muted); text-align: left; }
    @media (max-width: 700px) {
        .block-container { padding-top: 3.5rem; }
        [data-testid="stHorizontalBlock"]:has([data-testid="stTextArea"]) { flex-direction: column; }
        [data-testid="stHorizontalBlock"]:has([data-testid="stTextArea"]) > [data-testid="stColumn"] { width: 100%; flex: 1 1 auto; }
    }
    </style>
    """,
    unsafe_allow_html=True,  # Allow custom HTML and CSS
)


def current_run() -> ProcessRun | None:
    return st.session_state.get("process_run")


def capture_and_clear_question(input_key: str) -> None:
    """Keep the submitted text for this run, then empty the message composer."""
    st.session_state.pending_chat_question = st.session_state.get(input_key, "")
    st.session_state[input_key] = ""


def find_exercise_readme(directory: Path) -> Path | None:
    """Find the Markdown guide whose name corresponds to an exercise folder."""
    normalize = lambda value: "".join(character for character in value.lower() if character.isalnum())
    folder_key = normalize(directory.name)
    markdown_files = sorted(directory.glob("*.md"))
    for markdown_file in markdown_files:
        if normalize(markdown_file.stem) == folder_key:
            return markdown_file
    return next((path for path in markdown_files if path.name.lower() == "readme.md"), None)


def render_chat_message(role: str, content: object, timestamp: str) -> None:
    """Render one escaped user or assistant message as a chat bubble."""
    if isinstance(content, (dict, list)):
        text = json.dumps(content, indent=2, ensure_ascii=False, default=str)
    else:
        text = str(content)
    st.markdown(
        f'<div class="chat-row {role}"><div class="chat-bubble">'
        f'{html.escape(text)}<span class="chat-time">{html.escape(timestamp)}</span>'
        "</div></div>",
        unsafe_allow_html=True,
    )


with st.sidebar:
    st.title("Exercise Console")
    st.caption("GENAI WORKSPACE")
    exercises = discover_exercises(ROOT)
    if not exercises:
        st.warning("No exercise scripts found.")
        st.stop()
    st.subheader("Exercises")
    with st.container(height=365, border=False):
        selected = st.radio(
            "Exercise",
            exercises,
            format_func=lambda exercise: f"{exercise.label}  |  {TITLES.get(exercise.directory.name, exercise.directory.name)}",
            label_visibility="collapsed",
            key="exercise_selection",
        )
    st.caption(f"{len(exercises)} exercises")
    st.button("Refresh exercises", icon=":material/refresh:", on_click=lambda: None, use_container_width=True)
    st.divider()
    interpreters = list(dict.fromkeys([getattr(sys, "_base_executable", sys.executable), sys.executable]))
    interpreter = st.selectbox("Exercise Python", interpreters, disabled=current_run() is not None and current_run().active)
    with st.expander("Custom interpreter"):
        custom_interpreter = st.text_input("Python executable path", disabled=current_run() is not None and current_run().active)
    exercise_python = custom_interpreter.strip() or interpreter

script = st.selectbox("Exercise file", selected.scripts, format_func=lambda path: path.name) if len(selected.scripts) > 1 else selected.scripts[0]
exercise_key = selected.directory.name.lower()
guide = EXERCISE_GUIDES.get(exercise_key, (f"Run the Python activity in {selected.directory.name}.", "Type a question or input for this exercise."))
available_functions = public_functions(script)
handler = EXERCISE_HANDLERS.get(exercise_key) or next((name for name in ("answer_question", "answer_question_with_context", "generate_summary", "generate_summary_json") if name in available_functions), None)
st.title(f"{selected.label}: {TITLES.get(exercise_key, script.stem)}")
st.caption(f"{guide[0]}")


@st.fragment(run_every=0.5)
def console() -> None:
    run = current_run()
    active = run is not None and run.active
    if run is not None and not active and not st.session_state.get("completion_refreshed", False):
        st.session_state.completion_refreshed = True
        st.rerun()

    build_index = selected.directory.name.lower() in {"exercise3", "exercise4"}
    status_column, action_column = st.columns([2, 1])
    session_label = st.session_state.get("run_label")
    status_text = f"{run.status} · {session_label}" if run else "Ready"
    status_column.caption(f"STATUS · {status_text}")
    cancel = action_column.button(
        "Stop session", icon=":material/stop:", disabled=not active, use_container_width=True,
        help="Stop the exercise process and any pending questions. Results stay visible. You do not need to stop between questions. This cannot undo files or API requests already submitted.",
    )
    readme_clicked = action_column.button(
        "Readme.md", icon=":material/menu_book:", use_container_width=True,
        help="Show the instructions for the selected exercise.",
    )
    if readme_clicked:
        st.session_state.readme_script = str(script.resolve())
        st.rerun()
    build = False

    script_key = str(script.resolve())
    chat_sessions = st.session_state.setdefault("chat_messages_by_script", {})
    chat_messages = chat_sessions.setdefault(script_key, [])
    rendered_results = st.session_state.setdefault("rendered_chat_results", {})
    run_id = st.session_state.get("run_id")
    if run and run_id and st.session_state.get("run_script") == script_key:
        seen_count = rendered_results.get(run_id, 0)
        records = run.results()
        for record in records[seen_count:]:
            raw_timestamp = record.get("timestamp")
            try:
                timestamp = datetime.fromisoformat(raw_timestamp).astimezone().strftime("%m/%d/%Y %I:%M %p")
            except (TypeError, ValueError):
                timestamp = datetime.now().astimezone().strftime("%m/%d/%Y %I:%M %p")
            chat_messages.append({"role": "assistant", "content": record.get("answer", ""), "timestamp": timestamp})
        rendered_results[run_id] = len(records)

    st.subheader("Conversation", anchor=False)
    with st.container(height=355, border=True):
        if chat_messages:
            for message in chat_messages:
                render_chat_message(message["role"], message["content"], message["timestamp"])
        else:
            st.caption("Your conversation with this exercise will appear here.")

    with st.container(border=True):
        if build_index and not run:
            build = st.button("Build index", icon=":material/database:", use_container_width=True)
        else:
            build = False
        question_key = f"question_input_{script}"
        with st.form(f"question_form_{script}", clear_on_submit=False, enter_to_submit=True):
            question = st.text_input(
                "Question or text",
                placeholder=guide[1],
                label_visibility="collapsed",
                key=question_key,
            )
            _, _, _, send_column = st.columns([1, 1, 1, 0.6])
            with send_column:
                send = st.form_submit_button(
                    "Send",
                    icon=":material/send:",
                    type="primary",
                    use_container_width=True,
                    on_click=capture_and_clear_question,
                    args=(question_key,),
                )
        if send:
            question = st.session_state.pop("pending_chat_question", question)
            if not question.strip():
                st.warning("Type a question or paste text first.")
            else:
                try:
                    if active:
                        run = current_run()
                        if (
                            st.session_state.get("run_script") != str(script.resolve())
                            or st.session_state.get("run_handler") != handler
                        ):
                            st.error(
                                f"The active session belongs to {st.session_state.get('run_label', 'another exercise')}. "
                                "Stop that session before sending input to this exercise."
                            )
                            st.stop()
                    else:
                        if handler:
                            command = [exercise_python, "-u", str(ROOT / "exercise_console_worker.py"), str(script), handler]
                            label = selected.label
                        else:
                            command = [exercise_python, "-u", str(script)]
                            label = f"{selected.label} script"
                        run = ProcessRun(command, script.parent)
                        st.session_state.process_run = run
                        st.session_state.run_label = label
                        st.session_state.run_script = str(script.resolve())
                        st.session_state.run_handler = handler
                        st.session_state.question_mode = bool(handler)
                        st.session_state.run_id = str(uuid4())
                        st.session_state.completion_refreshed = False
                    payload = json.dumps({"question": question}, ensure_ascii=False) if st.session_state.get("question_mode", bool(handler)) else question
                    run.send(payload)
                    chat_messages.append({
                        "role": "user",
                        "content": question,
                        "timestamp": datetime.now().astimezone().strftime("%m/%d/%Y %I:%M %p"),
                    })
                except (OSError, ValueError, RuntimeError) as error:
                    st.error(f"Could not send input: {error}")
        if build:
            try:
                command = [exercise_python, "-u", str(script)]
                st.session_state.process_run = ProcessRun(command, script.parent)
                st.session_state.run_label = f"{selected.label} index build"
                st.session_state.run_script = str(script.resolve())
                st.session_state.run_handler = None
                st.session_state.run_id = str(uuid4())
                st.session_state.completion_refreshed = False
                st.rerun()
            except OSError as error:
                st.error(f"Could not build the index: {error}")

    st.subheader("Log", anchor=False)
    output = run.process_log() if run else "No run yet."
    with st.container(height=145, border=True):
        st.code(output, language=None, wrap_lines=True)
        st.download_button("Download log", output, file_name="exercise_execution.log", mime="text/plain", icon=":material/download:", disabled=run is None, use_container_width=True)
    if cancel and run:
        try:
            run.cancel()
            st.rerun()
        except (OSError, RuntimeError) as error:
            st.error(f"Cancellation failed: {error}")


if st.session_state.get("readme_script") == str(script.resolve()):
    if st.button("Back to conversation", icon=":material/arrow_back:"):
        st.session_state.pop("readme_script", None)
        st.rerun()
    readme_file = find_exercise_readme(selected.directory)
    if readme_file:
        st.markdown(readme_file.read_text(encoding="utf-8"))
    else:
        st.info("No Markdown instructions were found for this exercise.")
else:
    console()