import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EXERCISE7 = ROOT / "exercise7"
REQUIRED_MODULES = ("dotenv", "langchain_core", "langgraph", "groq")
HAS_EXERCISE7_DEPENDENCIES = all(importlib.util.find_spec(name) for name in REQUIRED_MODULES)


@unittest.skipUnless(HAS_EXERCISE7_DEPENDENCIES, "Exercise 7 dependencies are not installed in this Python environment")
class Exercise7Step2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(EXERCISE7))
        import database
        import database_tool_node
        import workflow

        database.create_database()
        cls.database_tool_node = database_tool_node
        cls.workflow = workflow

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(EXERCISE7))

    def build_mocked_workflow(self):
        return self.workflow.build_workflow()

    def test_edit_runs_the_human_sql_and_returns_answer_review(self):
        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", lambda state: {"sql_query": "SELECT ticket_id FROM TICKETS", "query_result": [], "sql_decision": "pending"}),
            patch.object(self.workflow, "execute_approved_sql_node", lambda state: {"sql_query": state["sql_query"], "query_result": [{"ticket_id": "INC-1003"}]}),
            patch.object(self.workflow, "format_response_node", lambda state: {"draft_answer": "INC-1003", "final_response": ""}),
        ):
            graph = self.build_mocked_workflow()
            response = self.workflow.invoke_with_memory(graph, "Show a ticket", "step2-edit")
            response = self.workflow.resume_with_memory(graph, "step2-edit", {"decision": "edit", "sql": "SELECT ticket_id FROM TICKETS LIMIT 1"})
            self.assertEqual(response["status"], "interrupted")
            self.assertEqual(response["interrupt"]["type"], "review_answer")

    def test_reject_never_executes_sql(self):
        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", lambda state: {"sql_query": "SELECT ticket_id FROM TICKETS", "query_result": [], "sql_decision": "pending"}),
            patch.object(self.workflow, "execute_approved_sql_node") as execute,
            patch.object(self.workflow, "format_rejected_response_node", lambda state: {"draft_answer": "Rejected for too broad", "final_response": ""}),
        ):
            graph = self.build_mocked_workflow()
            response = self.workflow.invoke_with_memory(graph, "Show all tickets", "step2-reject")
            response = self.workflow.resume_with_memory(graph, "step2-reject", {"decision": "reject", "reason": "Too broad"})
            execute.assert_not_called()
            self.assertEqual(response["interrupt"]["type"], "review_answer")

    def test_human_destructive_edit_is_blocked(self):
        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", lambda state: {"sql_query": "SELECT ticket_id FROM TICKETS", "query_result": [], "sql_decision": "pending"}),
        ):
            graph = self.build_mocked_workflow()
            response = self.workflow.invoke_with_memory(graph, "Show a ticket", "step2-destructive-edit")
            response = self.workflow.resume_with_memory(
                graph,
                "step2-destructive-edit",
                {"decision": "edit", "sql": "DELETE FROM TICKETS"},
            )
            self.assertEqual(response["status"], "interrupted")
            self.assertEqual(response["interrupt"]["type"], "approve_sql")
            self.assertIn("Only SELECT queries", response["interrupt"]["validation_error"])

    def test_read_only_cte_select_is_allowed(self):
        sql = "WITH open_counts AS (SELECT owner_id, COUNT(*) AS count FROM TICKETS WHERE status = 'Open' GROUP BY owner_id) SELECT owner_id FROM open_counts"
        self.assertEqual(self.database_tool_node.validate_read_only_sql(sql), sql)

    def test_with_clause_must_lead_to_select(self):
        with self.assertRaises(ValueError):
            self.database_tool_node.validate_read_only_sql("WITH removed AS (SELECT 1) DELETE FROM TICKETS")

    def test_redirect_replaces_the_plan_and_generates_new_sql(self):
        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", lambda state: {"sql_query": "SELECT 1", "query_result": [], "sql_decision": "pending"}),
        ):
            graph = self.build_mocked_workflow()
            response = self.workflow.invoke_with_memory(graph, "Show most urgent ticket", "step2-redirect")
            response = self.workflow.resume_with_memory(graph, "step2-redirect", {"decision": "redirect", "instruction": "Show tickets for Project Phoenix instead"})
            self.assertIn("interrupt", response)
            self.assertEqual(response["interrupt"]["type"], "approve_sql")

    def test_redirect_to_john_regenerates_sql_before_execution(self):
        questions = []

        def generate(state):
            questions.append(state["resolved_question"])
            sql = "SELECT 'Jane Doe'" if len(questions) == 1 else "SELECT 'John Doe'"
            return {"sql_query": sql, "query_result": [], "sql_decision": "pending"}

        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", generate),
            patch.object(self.workflow, "execute_approved_sql_node") as execute,
        ):
            graph = self.build_mocked_workflow()
            first = self.workflow.invoke_with_memory(graph, "How many tickets does Jane Doe have?", "redirect-john")
            self.assertEqual(first["interrupt"]["sql"], "SELECT 'Jane Doe'")
            redirected = self.workflow.resume_with_memory(
                graph, "redirect-john", {"decision": "redirect", "instruction": "Look for John Doe tickets"}
            )
            self.assertEqual(redirected["interrupt"]["sql"], "SELECT 'John Doe'")
            self.assertEqual(questions, ["How many tickets does Jane Doe have?", "Look for John Doe tickets"])
            execute.assert_not_called()

    def test_revise_has_no_second_database_call_then_accepts(self):
        execution_count = 0

        def counted_execute(state):
            nonlocal execution_count
            execution_count += 1
            return {"query_result": [{"ticket_id": "INC-1003"}]}

        with (
            patch.object(self.workflow, "resolve_followup_node", lambda state: {"resolved_question": state["question"], "context_response": ""}),
            patch.object(self.workflow, "entry_node", lambda state: {"needs_tool": True}),
            patch.object(self.workflow, "database_tool_node_llm", lambda state: {"sql_query": "SELECT ticket_id FROM TICKETS", "query_result": [], "sql_decision": "pending"}),
            patch.object(self.workflow, "execute_approved_sql_node", counted_execute),
            patch.object(self.workflow, "format_response_node", lambda state: {"draft_answer": "INC-1003", "final_response": ""}),
            patch.object(self.database_tool_node, "ask_llm", return_value="INC-1003 is the matching ticket."),
        ):
            graph = self.build_mocked_workflow()
            response = self.workflow.invoke_with_memory(graph, "Show a ticket", "step2-revise")
            response = self.workflow.resume_with_memory(graph, "step2-revise", {"decision": "approve"})
            response = self.workflow.resume_with_memory(graph, "step2-revise", {"decision": "revise", "feedback": "Answer in one sentence"})
            self.assertEqual(execution_count, 1)
            self.assertEqual(response["interrupt"]["type"], "review_answer")
            response = self.workflow.resume_with_memory(graph, "step2-revise", {"decision": "accept"})
            self.assertEqual(execution_count, 1)
            self.assertEqual(response["status"], "completed")

    def test_open_ticket_query_retries_ambiguous_status_and_uses_corrected_sql(self):
        ambiguous_sql = "SELECT owner FROM TICKETS WHERE status IN ('Open', 'In Progress')"
        corrected_sql = "SELECT owner FROM TICKETS WHERE status = 'Open'"
        with patch.object(self.database_tool_node, "get_database_schema", return_value="schema"), patch.object(
            self.database_tool_node,
            "ask_llm",
            side_effect=[ambiguous_sql, corrected_sql],
        ) as ask_llm:
            result = self.database_tool_node.generate_sql_query("Which employee has the least open tickets?")
        self.assertEqual(result, corrected_sql)
        self.assertEqual(ask_llm.call_count, 2)
        self.assertIn("Do not include 'In Progress'", ask_llm.call_args_list[1].args[0])

    def test_open_ticket_query_fails_closed_after_ambiguous_retry(self):
        ambiguous_sql = "SELECT owner FROM TICKETS WHERE status IN ('Open', 'In Progress')"
        with patch.object(self.database_tool_node, "get_database_schema", return_value="schema"), patch.object(
            self.database_tool_node,
            "ask_llm",
            return_value=ambiguous_sql,
        ):
            with self.assertRaisesRegex(ValueError, "must count status = 'Open' only"):
                self.database_tool_node.generate_sql_query("Which employee has the least open tickets?")


if __name__ == "__main__":
    unittest.main()
