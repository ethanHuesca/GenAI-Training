# GEN AI Upskilling Training

This document describes a hands-on exercise designed to help participants get familiar with Agentic frameworks, memory implementation, interruptions and human in the loop (HITL) integration.

This exercise builds on Exercise 6 (SQL workflow) and Exercise 6.5 (memory). You must **extend your existing workflow**, not start from scratch.

## Objective

The main objective of this exercise is to learn and implement the following concepts:

- Memory Implementation
- InMemorySaver (checkpointer)
- Thread id
- Interruptions (`interrupt`)
- Human in the loop (`Command(resume=...)`, `Command(goto=..., update=...)`)

By the end of this exercise, participants will understand how to pause a LangGraph workflow, let a human inspect and modify what the agent is about to do, and resume (or redirect) the same conversation without losing context.

---

## Exercise Description

Take the Text-to-SQL workflow from Exercises 6 and 6.5 and turn it into a **supervised agent**. The agent must never execute a SQL query against the database, nor deliver a final answer, without giving the human the chance to intervene.

The workflow must be able to:

- Understand a user's request (with memory of the conversation, same `thread_id`)
- Decide whether a tool is required
- Generate a SQL query with the LLM
- **Pause** before executing the query and ask the human for a decision
- Execute the query only after the human decision allows it
- **Pause** again before sending the final answer and let the human accept it or ask for changes
- Keep the full conversation in memory across pauses, resumes and new questions

### Required interruption points

| # | Node / checkpoint | What is shown to the human | Allowed decisions |
|---|-------------------|----------------------------|-------------------|
| 1 | `approve_sql` (before the DB tool runs) | The user question and the generated SQL | `approve`, `edit` (human writes a new SQL), `reject` (with a reason), `redirect` (human gives a new instruction) |
| 2 | `review_answer` (before the answer is returned) | The drafted natural-language answer | `accept`, `revise` (human gives feedback and the LLM rewrites the answer) |

Decision behavior:

- `approve` → run the SQL as generated.
- `edit` → run the SQL provided by the human (it must still pass the read-only guard).
- `reject` → do NOT run any SQL. The LLM answers the user explaining that the query was rejected and why, or asks a clarifying question. The reason is stored in memory.
- `redirect` → the human changes the agent flow: the human instruction replaces the current plan and the workflow goes back to the SQL generation node (use `Command(goto=..., update=...)`), keeping the conversation history.
- `accept` → return the answer to the user.
- `revise` → send the feedback to the LLM, regenerate the answer using the same query results (no new DB call) and interrupt again.

### Step 1

* Reuse your Exercise 6.5 workflow (state, nodes, `InMemorySaver`, `thread_id`).
* Add the two interruption nodes using `interrupt()`. The payload passed to `interrupt()` must be a JSON-serializable dict containing at least `type`, the data to review, and the `allowed_decisions`.
* Resume the graph with `Command(resume={...})` using the **same** `thread_id`.

### Step 2

* Implement the `redirect` decision using `Command(goto=..., update=...)` (or conditional edges that achieve the same result).
* Keep the read-only SQL guard from Exercise 6 (Challenge 2): no `INSERT/UPDATE/DELETE/DROP/CREATE/ALTER/MERGE/TRUNCATE`. It must also apply to SQL typed by the human in `edit`.
* Remember: when a graph resumes, the interrupted node **re-runs from its beginning**. Do not put side effects (DB calls, LLM calls that cost money, state mutations) before `interrupt()` in the same node, or make them idempotent.

### Step 3 (Backend API)

Expose the workflow through your existing application.

| Endpoint | Purpose |
|----------|---------|
| `POST /chat` `{thread_id, message}` | Send a user message. Runs the graph until it finishes or hits an interrupt. |
| `POST /resume` `{thread_id, decision, payload}` | Send the human decision and continue the graph. |
| `GET /state/{thread_id}` | Return the conversation history and, if present, the pending interrupt. |

Every response from `/chat` and `/resume` must include a `status` field: `"interrupted"` (with the `interrupt` payload) or `"completed"` (with the final answer).

### Step 4 (UI)

Build a chat UI (Streamlit, Gradio, Chainlit, React, plain HTML... your choice) that:

- Looks like a chatbot (WhatsApp-style): conversation history displayed, **not** raw intermediate steps.
- When the backend returns `interrupted`, shows an **approval panel** inside the chat with: the generated SQL (editable text box), and buttons/inputs for `Approve`, `Edit & run`, `Reject` (reason), `Redirect` (new instruction). The same for the answer review (`Accept`, `Revise` with feedback).
- Keeps the same `thread_id` for the whole session and supports a "New conversation" button that creates a new `thread_id`.
- The chat input is disabled (or clearly blocked) while a decision is pending.

---

## Important Notes

- The workflow must not invoke tools unnecessarily. Questions answerable from memory (e.g. "list them") must skip the SQL and the SQL approval step. Only the answer review interrupt may still apply.
- Memory and interrupts must work together: after any pause/resume the next question must still use the previous context.
- `InMemorySaver` is enough (data is lost on restart). A persistent checkpointer is a bonus, not a requirement.
- Use only SELECT statements. Never hardcode API keys or DB credentials; read them from environment variables (`.env` is not submitted).
- Do not bypass the interrupts with flags such as `auto_approve=True` in the submitted version.

## Pre-requisites

- Basic programming knowledge (Python, .NET, or similar)
- An active API key or access to at least one LLM provider
- A local development environment set up (VS Code)
- The database and workflow from Exercises 6 and 6.5
- Completion of previous exercises is recommended

---

## Acceptance Criteria

✅ Memory implemented to the workflow

✅ Interruptions

✅ Human in the loop. Human must intervene in the flow and change the agent flow at any moment.

"At any moment" means at **every** interruption point defined above, with every allowed decision, and also between turns (a new question after a pause/resume in the same thread).

## Stack to Use

### Libraries / Frameworks

- OpenAI SDK
- LangChain
- LangGraph
- Semantic Kernel
- Any equivalent GenAI SDK

### Languages

- Python (backend)
- Any UI technology for the front end (Python UI frameworks preferred)

---

## Evaluation

The solution will be evaluated as follows:

1. Trainee will upload the python files and UI file to the provided assistant
2. Reviewer agent will check the scripts, validate against the readme exercise and evaluate the solution
3. Reviewer agent will return 100% or 0% based on its evaluation

### Scoring rule (binary)

The reviewer returns **100%** only if **all** mandatory checks below pass. If **any** mandatory check fails, the result is **0%**. There is no partial score.
If extra items added to the solution, the result is **0%**

### Reviewer checklist (mandatory checks)

The reviewer must find concrete evidence in the code for each item. "Evidence" means the file and the code that implements it.

**A. Memory**

- [ ] A1. The graph is compiled with a checkpointer (`InMemorySaver` or equivalent): `compile(checkpointer=...)`.
- [ ] A2. Every `invoke`/`stream` call passes `config={"configurable": {"thread_id": ...}}`, and the same `thread_id` is reused across messages and resumes.
- [ ] A3. Conversation history is part of the state (e.g. `messages` with `add_messages`) and is used by the LLM when deciding/generating.
- [ ] A4. A follow-up question can be answered from memory without calling the SQL tool (routing logic exists).

**B. Interruptions**

- [ ] B1. `interrupt()` is called in a node before SQL execution (`approve_sql` or equivalent).
- [ ] B2. `interrupt()` is called in a node before the final answer is returned (`review_answer` or equivalent).
- [ ] B3. The interrupt payload is a serializable dict with the data to review and the allowed decisions.
- [ ] B4. The graph is resumed with `Command(resume=...)` on the same `thread_id`.
- [ ] B5. No DB execution or irreversible side effect happens before `interrupt()` in the same node, or it is idempotent.

**C. Human in the loop**

- [ ] C1. `approve`, `edit`, `reject` and `redirect` are all implemented and lead to different paths in the graph.
- [ ] C2. `accept` and `revise` are implemented; `revise` regenerates the answer without a new DB call and interrupts again.
- [ ] C3. `redirect` changes the flow using `Command(goto=..., update=...)` or equivalent conditional routing, preserving history.
- [ ] C4. SQL edited by the human goes through the same read-only guard as LLM-generated SQL; a destructive statement is blocked.
- [ ] C5. There is no code path that executes SQL without passing through the approval node.


**D. UI**

- [ ] E1. Chat-style UI showing conversation history only (no raw intermediate steps).
- [ ] E2. The UI renders the approval panel for SQL (with editable SQL and the four decisions) and the answer review panel (two decisions).
- [ ] E3. The UI sends the human decision to `/resume` with the same `thread_id`; chat input is blocked while a decision is pending.
- [ ] E4. "New conversation" creates a new `thread_id` and starts with empty memory.

**F. Quality and safety**

- [ ] F1. No hardcoded secrets in the submitted files.
- [ ] F2. Read-only SQL guard exists in the code.
- [ ] F3. Code can be understood and run following the instructions in a short `README`/comments (how to install, env variables, how to start backend and UI).

### Scenarios the reviewer must be able to trace in the code

1. **Happy path with memory**: "How many certifications does Jane Doe have?" → SQL interrupt → `approve` → answer review → `accept`. Then "List them" → answered from memory (no SQL interrupt) → `accept`.
2. **Edit**: the human changes the SQL (e.g. adds `LIMIT 1`) → the edited SQL is the one executed.
3. **Reject**: the human rejects with a reason → no SQL runs → the agent replies explaining it; next message still remembers the reason.
4. **Redirect**: while reviewing the SQL for "most urgent ticket", the human redirects to "show tickets of Project Phoenix instead" → flow goes back to SQL generation with the new instruction.
5. **Revise**: the human asks "answer in one sentence" → the answer is regenerated from the same results and shown again for review.
6. **Guard**: the human edits the SQL to `DELETE FROM tickets` → blocked, nothing is executed.

---

## Challenges (optional, do not affect the score)

### Challenge 1

Use a persistent checkpointer (SQLite or Postgres) so pending interrupts survive a server restart.

### Challenge 2

Add a tool-call timeout: if the human does not answer in N minutes, the graph resumes with `reject` automatically.

### Challenge 3

Add an audit log (who approved/edited/rejected, when, original vs. final SQL).

---

## References

* https://docs.langchain.com/oss/python/langgraph/interrupts
* https://docs.langchain.com/oss/python/langgraph/add-memory
* https://docs.langchain.com/oss/python/concepts/memory
* https://docs.langchain.com/oss/python/langgraph/persistence
* https://docs.langchain.com/oss/python/langchain/human-in-the-loop

### IMPORTANT NOTE

**The UI for the review must be chatbot type, like WhatsApp or any other chat UI. The history of the conversation must be displayed, not the intermediate steps or SQL queries, except inside the approval panel where the human must see and be able to edit the SQL.**

---

## Exercise 7 Implementation Notes — Step 1

Exercise 7 uses a separate copy of the Exercise 6.5 workflow. Exercise 6 and 6.5 are
not modified by these changes.

Before running the workflow:

1. Create `exercise7/.env` from `exercise7/.env.example`.
2. Set `GROQ_API_KEY` in that local file.
3. Do not commit `.env` or API keys.
4. Run the copied entry script with the Exercise 7 interpreter.

The copied workflow currently includes:

- `InMemorySaver` and a `thread_id` per conversation.
- `interrupt()` before SQL execution in `approve_sql_node`.
- `interrupt()` before the final answer in `review_answer_node`.
- `approve`, `edit`, `reject`, and `redirect` SQL-review state.
- `accept` and `revise` answer-review state.
- The same read-only SQL guard for generated and human-edited SQL.
- Separate `exercise7.db` and `exercise7/.env` paths.

The SQL and answer interrupts return JSON-serializable payload dictionaries with
`type`, review data, and `allowed_decisions`. The workflow is resumed with
`resume_with_memory()` and the same thread ID.

## Exercise 7 Implementation Notes — Step 2

Step 2 implements the decision behavior required after each SQL review:

- **Edit** validates the human-written SQL, stores it in state, and executes that exact SQL.
- **Reject** stores the human reason, creates a natural-language rejection draft, and never runs SQL.
- **Redirect** returns `Command(goto="database_tool_node", update={...})`, replaces the
  resolved question with the human instruction, clears the old SQL and rows, and regenerates
  SQL. The conversation history and original question remain checkpointed.
- **Revise** uses the existing `draft_answer`, `query_result`, and `sql_query`; it does not
  call `execute_approved_sql_node` again. It rewrites only the natural-language answer and
  interrupts for review again.

SQL safety is enforced twice:

1. `validate_read_only_sql()` rejects non-SELECT statements, forbidden write/administrative
   keywords, multiple statements, and code fences before execution.
2. SQLite opens Exercise 7's database with `mode=ro`, so write operations are rejected by
   the database connection even if a malformed statement reaches execution.

Human-edited SQL goes through the same `validate_read_only_sql()` function used for
LLM-generated SQL. The SQL review interrupt is idempotent by design: SQL generation occurs
before the interrupt, and database execution occurs only after an approved or edited resume.

## Exercise 7 Implementation Notes — Step 3 (Backend API)

`api.py` exposes the workflow over a local standard-library HTTP server. Run it from
inside the `exercise7` folder with the same Python interpreter used for the exercises:

```powershell
python api.py
```

The server listens on `http://127.0.0.1:8000` by default. It is local-only; it does not
listen on the network interface for remote clients.

Endpoints:

- `POST /chat` with `{"thread_id": "...", "message": "..."}` invokes a new turn.
- `POST /resume` with `{"thread_id": "...", "decision": "approve", "payload": {}}`
  resumes the same thread. Put decision-specific values such as `sql`, `reason`,
  `instruction`, or `feedback` in `payload`.
- `GET /state/{thread_id}` returns serialized conversation history and a pending
  interrupt, if the thread is waiting for review.

Both POST endpoints return `status: "interrupted"` with an `interrupt` payload when the
workflow pauses, or `status: "completed"` with `final_response` when the turn finishes.
The API holds one `InMemorySaver` graph for its process lifetime; memory and pending
interrupts are lost when the API process stops. When Exercise 7 is used in the existing
Streamlit GUI, its worker starts a local API automatically on an available port and
sends questions to `/chat` and review decisions to `/resume`. The worker retains the
thread ID until **New conversation** creates a new one. The independent API server
described above has its own separate in-memory conversations.
