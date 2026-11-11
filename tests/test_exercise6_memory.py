import importlib.util
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
EXERCISE6 = ROOT / "exercise6"
REQUIRED_MODULES = (
    "langchain_chroma",
    "langchain_core",
    "langchain_groq",
    "langchain_huggingface",
    "langgraph",
    "dotenv",
)
HAS_EXERCISE6_DEPENDENCIES = all(importlib.util.find_spec(name) for name in REQUIRED_MODULES)


@unittest.skipUnless(HAS_EXERCISE6_DEPENDENCIES, "Exercise 6 dependencies are not installed in this Python environment")
class Exercise6MemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(EXERCISE6))
        import followup_node
        import rag_node
        import workflow

        cls.followup_node = followup_node
        cls.rag_node = rag_node
        cls.workflow = workflow

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(EXERCISE6))

    def test_turn_history_is_checkpointed_and_thread_scoped(self):
        seen_history_sizes = []

        def fake_entry_node(state):
            return {"needs_tool": False}

        def fake_rag_node(state):
            seen_history_sizes.append(len(state.get("messages", [])))
            return {"final_response": f"Reply to: {state['question']}"}

        with (
            patch.object(self.workflow, "entry_node", fake_entry_node),
            patch.object(
                self.workflow,
                "resolve_followup_node",
                lambda state: {"resolved_question": state["question"], "context_response": ""},
            ),
            patch.object(self.workflow, "RAG_node", fake_rag_node),
        ):
            graph = self.workflow.build_workflow()
            first = self.workflow.invoke_with_memory(graph, "How many certifications does Jane have?", "thread-a")
            follow_up = self.workflow.invoke_with_memory(graph, "List them", "thread-a")
            separate = self.workflow.invoke_with_memory(graph, "Explain printer setup", "thread-b")

        self.assertEqual(first["final_response"], "Reply to: How many certifications does Jane have?")
        self.assertEqual(follow_up["final_response"], "Reply to: List them")
        self.assertEqual(separate["final_response"], "Reply to: Explain printer setup")
        self.assertEqual(seen_history_sizes, [1, 3, 1])

        config_a = {"configurable": {"thread_id": "thread-a"}}
        config_b = {"configurable": {"thread_id": "thread-b"}}
        history_a = graph.get_state(config_a).values["messages"]
        history_b = graph.get_state(config_b).values["messages"]
        self.assertEqual(len(history_a), 4)
        self.assertEqual([message.type for message in history_a], ["human", "ai", "human", "ai"])
        self.assertEqual(len(history_b), 2)
        self.assertEqual([message.type for message in history_b], ["human", "ai"])

    def test_followup_is_rewritten_with_prior_person(self):
        from langchain_core.messages import AIMessage, HumanMessage

        state = {
            "question": "And what are those ticket numbers?",
            "messages": [
                HumanMessage(content="Who has the most open tickets?"),
                AIMessage(content="Luis Ramirez has the most open tickets."),
                HumanMessage(content="And what are those ticket numbers?"),
            ],
        }
        with patch.object(
            self.followup_node,
            "ask_llm",
            return_value="QUERY: Which open tickets are assigned to Luis Ramirez?",
        ):
            result = self.followup_node.resolve_followup_node(state)

        self.assertEqual(result["resolved_question"], "Which open tickets are assigned to Luis Ramirez?")
        self.assertEqual(result["context_response"], "")

    def test_followup_can_be_answered_from_prior_conversation(self):
        from langchain_core.messages import AIMessage, HumanMessage

        state = {
            "question": "Explain step 2 please.",
            "messages": [
                HumanMessage(content="How do I install a printer?"),
                AIMessage(content="1. Connect the printer. 2. Install its driver. 3. Print a test page."),
                HumanMessage(content="Explain step 2 please."),
            ],
        }
        with patch.object(self.followup_node, "ask_llm", return_value="ANSWER: Install the printer driver so your computer can communicate with it."):
            result = self.followup_node.resolve_followup_node(state)

        self.assertEqual(result["context_response"], "Install the printer driver so your computer can communicate with it.")
        self.assertEqual(self.followup_node.route_after_followup(result), "context_response_node")

    def test_first_turn_does_not_need_followup_resolution_call(self):
        from langchain_core.messages import HumanMessage

        state = {"question": "What is the most urgent ticket?", "messages": [HumanMessage(content="What is the most urgent ticket?")]}
        with patch.object(self.followup_node, "ask_llm", side_effect=AssertionError("first turns need no resolver call")):
            result = self.followup_node.resolve_followup_node(state)
        self.assertEqual(result["resolved_question"], state["question"])
        self.assertEqual(result["context_response"], "")

    def test_unrecognized_resolver_output_fails_instead_of_guessing(self):
        from langchain_core.messages import AIMessage, HumanMessage

        state = {
            "question": "And what are those ticket numbers?",
            "messages": [
                HumanMessage(content="Who has the most open tickets?"),
                AIMessage(content="Luis Ramirez has the most open tickets."),
                HumanMessage(content="And what are those ticket numbers?"),
            ],
        }
        with patch.object(self.followup_node, "ask_llm", return_value="Maybe Luis?"):
            with self.assertRaisesRegex(ValueError, "rephrase it as a complete question"):
                self.followup_node.resolve_followup_node(state)

    def test_rag_retries_unknown_when_retrieval_is_relevant(self):
        document = SimpleNamespace(
            page_content="Open Settings, tap Mail or Email, then choose Add Account.",
            metadata={"topic": "Setting Up a Mobile Device for Company Email"},
        )
        vector_store = SimpleNamespace(
            similarity_search_with_relevance_scores=lambda question, k: [(document, 0.65)]
        )
        with (
            patch.object(self.rag_node, "_get_rag_vector_store", return_value=vector_store),
            patch.object(self.rag_node, "ask_llm", side_effect=["I don't know.", "Open Settings, tap Mail or Email, then choose Add Account."]) as ask,
        ):
            result = self.rag_node.RAG_node({"question": "How do I set company email on my phone?"})

        self.assertIn("Add Account", result["final_response"])
        self.assertEqual(ask.call_count, 2)
        self.assertIn("Setting Up a Mobile Device for Company Email", result["rag_context"])

    def test_rag_does_not_retry_unknown_for_irrelevant_retrieval(self):
        document = SimpleNamespace(page_content="Printer setup instructions.", metadata={"topic": "Printers"})
        vector_store = SimpleNamespace(
            similarity_search_with_relevance_scores=lambda question, k: [(document, 0.10)]
        )
        with (
            patch.object(self.rag_node, "_get_rag_vector_store", return_value=vector_store),
            patch.object(self.rag_node, "ask_llm", return_value="I don't know.") as ask,
        ):
            result = self.rag_node.RAG_node({"question": "How do I configure company email on my phone?"})

        self.assertTrue(result["final_response"].endswith("I don't know."))
        self.assertEqual(ask.call_count, 1)

    def test_database_final_reply_does_not_include_sql(self):
        from database_tool_node import format_response_node

        state = {
            "question": "How many open tickets does Project Phoenix have?",
            "resolved_question": "How many open tickets does Project Phoenix have?",
            "sql_query": "SELECT open_tickets FROM PROJECTS WHERE name='Phoenix'",
            "query_result": [{"open_tickets": 5}],
        }
        with patch("database_tool_node.ask_llm", return_value="Phoenix has 5 open tickets."):
            result = format_response_node(state)
        self.assertEqual(result["final_response"], "Phoenix has 5 open tickets.")
        self.assertNotIn("SQL used:", result["final_response"])

    def test_create_database_is_safe_to_repeat_with_open_connection(self):
        import sqlite3

        from database import create_database, get_table_counts

        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "exercise6.db"
            create_database(database_path)
            initial_counts = get_table_counts(database_path)
            with closing(sqlite3.connect(database_path)) as open_connection:
                open_connection.execute("SELECT COUNT(*) FROM TICKETS").fetchone()
                create_database(database_path)
                self.assertEqual(open_connection.execute("SELECT COUNT(*) FROM TICKETS").fetchone()[0], 10)
            self.assertEqual(get_table_counts(database_path), initial_counts)


if __name__ == "__main__":
    unittest.main()