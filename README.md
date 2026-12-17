# Exercise Console

A local Streamlit interface for running the workspace exercises. On Windows,
double-click `launch_gui.bat` in File Explorer. It installs the small GUI dependency
if necessary and opens the app in your browser. No terminal commands are required
for normal use. A launcher window stays open while the server is running.

## Running exercises

1. Select an exercise from the scrollable sidebar.
2. Read the short description and starter suggestion below the exercise title.
3. Type a question or paste text in **Input** and click **Send**. The first input
   starts the exercise automatically; later inputs reuse the same session.
4. Read answers in **Output**, and startup messages/errors in **Log**. **Stop session**
   stops the local process and its descendants.

Input, Output, and Log are full-width stacked terminal panels with independent
scroll areas. The interface uses a GitHub-inspired dark palette: charcoal surfaces,
gray text and borders, blue links, and green primary buttons.

Question sessions remain active between questions. You do not need to stop after
each answer. **Stop session** ends the entire local session, including pending
questions, but keeps displayed results. The next **Send** starts a new session.
It cannot undo submitted API requests or file changes. Send `exit` to finish cleanly.
Exercises 3 and 4 expose a **Build index** button before asking questions. Exercise
6's RAG route uses Exercise 3's index.
Exercise 2's script still writes its classification results, and indexing scripts
still update their indexes. Cancel does not roll back files or undo remote API
requests that have already been submitted.

## Exercise Scope And Examples

1. **Summarization:** paste text on any topic, rather than asking general questions.
   The GUI returns a plain-text sentence of up to 30 words. Example input:
   "Our restaurant serves seasonal dishes and offers friendly service in a relaxed
   atmosphere." The assignment also includes JSON summaries, but that is a separate
   function, not the current GUI handler.
2. **Classification:** paste text for Reviews, Marketing & Promotion, Academic,
   Sports/Leagues, or Finance & Expenses. Example: "The restaurant was very good and
   the service was great." Another: "Save 20% on our new product this weekend."
   Output is category/subcategory JSON, not a conversational answer.
3. **IT knowledge retrieval:** only the indexed CSV's IT support articles, including
   email, VPN, password/PIN resets, printers, backups, networking, Office, and device
   troubleshooting. Ask "How do I configure VPN access for remote work?" or
   "What do I need before setting up company email on my phone?" No live tickets.
4. **Multi-format retrieval:** only Cleaning, Metal Music, Pets, Transformers, and
   World Cup documents. Ask "What should a daily cleaning routine include?",
   "How does positive reinforcement help with pets training?", or
   "What is the Autobot-Decepticon conflict?" Generic questions such as
   "what can you do" intentionally fail the topic-scope check.
5. **Mock tools:** employee/ticket lookup, IT article search, calculator, temperatures
   for Monterrey/Mexico City/Guadalajara, and IT Helpdesk/HR Office hours. Ask
   "Show employee 1001", "What is the status of ticket INC-12345?", or
   "Calculate (12 + 3) * 4". Facts are mock data, not live company/weather data.
6. **Database workflow:** read-only queries over seeded tickets, employees, projects,
   clients, and certifications, plus Exercise 3's indexed IT knowledge. Ask
   "How many open tickets does Project Phoenix have?", "Which employee has the most
   open tickets?", or "What is the most urgent ticket?" It does not query live
   company records or permit database updates.
7. **Supervised SQL & RAG workflow:** similar sources to Exercise 6, but with human
   review before SQL runs and before an answer is delivered. Choose Approve, Edit & run,
   Reject, or Redirect at the SQL review panel; then Accept or Revise the drafted answer.
   The question box is disabled while a review decision is pending. Exercise 7 uses its
   own `exercise7.db` and `exercise7/.env`; its RAG path reuses Exercise 3's index.
   If `exercise7/.env` is absent, it falls back to the local `exercise2/.env` for Groq settings.

When Exercise 7 starts from the GUI, its worker automatically starts the local API
on an available loopback port. Questions use `/chat`, review decisions use `/resume`,
and the same thread ID is retained until **New conversation** is selected. No separate
terminal is required. The API can also be started independently for testing:

```powershell
cd exercise7
python api.py
```

When started independently, the API listens on `http://127.0.0.1:8000`. It provides
`POST /chat`, `POST /resume`, and `GET /state/{thread_id}`. An independently started
server has separate in-memory conversations from the GUI worker's API.

The console sends input to Python scripts, not to a PowerShell or operating-system
shell. Multiline text is preserved for recognized question handlers. New exercises with a
module-level `answer_question(question)` function are automatically supported;
otherwise input is sent to the script's standard input.

Only one process can run per browser session. Switching sidebar selections does
not stop an active process; the console identifies the running exercise. Cancel
before closing the browser or launcher. Logs are retained in session memory, capped
at approximately 200 KB, and can be downloaded. They are not automatically saved.
Only process lifecycle events and inputs receive launcher timestamps; exercise
stdout/stderr is displayed in the log as emitted. Answers and logs include
per-question execution time. The session stays open for follow-up questions, but
no session-duration timer is shown in the header.

## Python dependencies and credentials

The launcher prefers `.venv/Scripts/python.exe` for Streamlit and otherwise uses
Python on PATH. **Exercise Python** in the sidebar selects the interpreter used for
exercise subprocesses; it defaults to the base/system interpreter to reuse existing
exercise dependencies. You can select the GUI's virtual environment instead, or
enter another Python executable under **Custom interpreter**. Streamlit is not
required in the exercise interpreter. If exercise packages are missing, install them
into your chosen environment once, for example:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-exercises.txt
```

The GUI-only install deliberately does not download embedding models or large ML
dependencies. Missing exercise dependencies appear in the execution log rather than
crashing the GUI. Python 3.11 or 3.12 is recommended if ML packages do not yet support
your Python version. The exercise dependency list is not a pinned reproducibility
lockfile; use versions compatible with your existing exercise environment.

Exercises 1-6 use Groq. Exercise 1 checks its local `.env`, the workspace-root
`.env`, then reuses `exercise2/.env` for `GROQ_API_KEY`; the optional model name is
`MODEL_NAME`. All six exercises default to `openai/gpt-oss-20b` through Groq.
Exercises 2-6 retain their existing local credential configuration. An explicit
`MODEL_NAME` environment setting overrides the default; Exercise 4 also accepts a
`model_name` argument. Cancel an existing session before sending a question after
changing model configuration so a new worker loads the updated code.
No keys need to be entered into the GUI. Do not share this app
publicly: it executes local code and displays script output.

## Adding exercises

Add an `exercise7`, `exercise8`, etc. folder with a `*_activity.py` script, then
click **Refresh exercises**. If no such filename exists, all `.py` files in that
folder are offered in a script selector. No central list needs to change.
New scripts can use ordinary `input()` / `print()` for interactive use. A module-level
`answer_question(question)` function is automatically detected for question handling;
guard demo execution with `if __name__ == "__main__":` so importing it is safe.
Exercise-specific handlers are configured in `EXERCISE_HANDLERS` in
`streamlit_app.py`.

## Development

```powershell
.venv/Scripts/python.exe -m streamlit run streamlit_app.py
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

The runner uses separate Python processes so blocking LLM calls do not freeze the
interface. stdout and stderr are merged to retain their emitted order, and a
background reader captures prompts even without trailing newlines. The GUI refreshes
every half second. Cancellation uses Windows `taskkill /T /F` or a POSIX process
group, without invoking a shell.

Streamlit is the recommended simple local option here. Gradio is a good alternative
for model demos and chat-centric interfaces. NiceGUI offers more control over a
continuously streaming console but requires more UI plumbing. PySide6 is suitable
for a packaged desktop application, with a larger implementation and packaging cost.