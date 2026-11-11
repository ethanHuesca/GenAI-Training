"""Exercise 5 - Step 1: mock functions for tool-calling practice.

- Initial configuration
- Mock business data
- Mock functions that simulate external operations

"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from groq import Groq


# Initial configuration reused from previous exercises.
BASE_DIR = Path(__file__).parent
ENV_PATH = BASE_DIR / ".env"

# Load environment values now so future steps can use them directly.
load_dotenv(dotenv_path=ENV_PATH)

MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-20b")

EMPLOYEES_PATH = BASE_DIR / "mock_employees.json"
TICKETS_PATH = BASE_DIR / "mock_tickets.json"
KNOWLEDGE_BASE_PATH = BASE_DIR / "mock_kb.json"
TEMPERATURES_PATH = BASE_DIR / "mock_temperatures.json"
BUSINESS_HOURS_PATH = BASE_DIR / "mock_business_hours.json"


def load_json_file(file_path: Path):
    """Load JSON data from a local file path."""
    if not file_path.exists():
        raise FileNotFoundError(f"Required mock data file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


# Mock data sources loaded from JSON files for cleaner separation.
EMPLOYEES = load_json_file(EMPLOYEES_PATH)
TICKETS = load_json_file(TICKETS_PATH)
KNOWLEDGE_BASE = load_json_file(KNOWLEDGE_BASE_PATH)
TEMPERATURES = load_json_file(TEMPERATURES_PATH)
BUSINESS_HOURS = load_json_file(BUSINESS_HOURS_PATH)


def get_employee_information(employee_id: str) -> dict:
    """Return employee information by employee id."""
    employee = EMPLOYEES.get(employee_id)
    if not employee:
        return {
            "error": "Employee not found",
            "employee_id": employee_id,
        }
    return employee


def get_ticket_status(ticket_id: str) -> dict:
    """Return ticket status by ticket id."""
    ticket = TICKETS.get(ticket_id)
    if not ticket:
        return {
            "error": "Ticket not found",
            "ticket_id": ticket_id,
        }
    return ticket


def search_knowledge_base(keyword: str) -> dict:
    """Search the mock knowledge base using a keyword."""
    normalized_keyword = keyword.strip().lower()
    for item in KNOWLEDGE_BASE:
        if normalized_keyword in item["article"].lower() or normalized_keyword in item["keywords"]:
            return {"article": item["article"]}

    return {
        "article": "No article found",
        "keyword": keyword,
    }


def get_temperature(city: str) -> dict:
    """Return mock temperature for a city."""
    normalized_city = city.strip().lower()
    weather = TEMPERATURES.get(normalized_city)
    if not weather:
        return {
            "error": "City not found",
            "city": city,
        }
    return weather


def get_business_hours(service_code: str) -> dict:
    """Return business hours for an internal service."""
    hours = BUSINESS_HOURS.get(service_code.strip().lower())
    if not hours:
        return {
            "error": "Service not found",
            "service_code": service_code,
        }
    return hours


def calculate(expression: str) -> dict:
    """Safely evaluate a basic arithmetic expression."""
    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError:
        return {
            "error": "Invalid expression syntax",
            "expression": expression,
        }

    allowed_binary_operators = {
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Mod,
        ast.Pow,
    }
    allowed_unary_operators = {ast.UAdd, ast.USub}

    def eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return eval_node(node.body)

        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)

        if isinstance(node, ast.BinOp) and type(node.op) in allowed_binary_operators:
            left = eval_node(node.left)
            right = eval_node(node.right)

            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Mod):
                return left % right
            if isinstance(node.op, ast.Pow):
                return left ** right

        if isinstance(node, ast.UnaryOp) and type(node.op) in allowed_unary_operators:
            value = eval_node(node.operand)
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.USub):
                return -value

        raise ValueError("Expression includes unsupported operations")

    try:
        result = eval_node(parsed)
    except ZeroDivisionError:
        return {
            "error": "Division by zero",
            "expression": expression,
        }
    except ValueError as error:
        return {
            "error": str(error),
            "expression": expression,
        }

    return {
        "expression": expression,
        "result": result,
    }


# Step 2: tool registration metadata for LLM function/tool calling.
# Structure follows OpenAI/Groq tool-calling format.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_employee_information",
            "description": "Retrieve employee profile data by employee_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {
                        "type": "string",
                        "description": "Employee identifier, for example: 1001",
                    }
                },
                "required": ["employee_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ticket_status",
            "description": "Retrieve incident ticket status and priority by ticket_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_id": {
                        "type": "string",
                        "description": "Incident id, for example: INC-12345",
                    }
                },
                "required": ["ticket_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Search internal knowledge base articles by a keyword.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "Keyword to search, for example: password",
                    }
                },
                "required": ["keyword"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_temperature",
            "description": "Get current mock temperature for a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "City name, for example: Monterrey",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_business_hours",
            "description": "Get business hours for an internal service code.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_code": {
                        "type": "string",
                        "description": "Service code, for example: it_helpdesk",
                    }
                },
                "required": ["service_code"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Evaluate a basic arithmetic expression like 12*(4+3)-5.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Arithmetic expression with +, -, *, /, %, ** and parentheses.",
                    }
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
]


# Function map used by the tool dispatcher. Bridge between “LLM decides tool name” and “Python executes function”
TOOL_FUNCTIONS = {
    "get_employee_information": get_employee_information,
    "get_ticket_status": get_ticket_status,
    "search_knowledge_base": search_knowledge_base,
    "get_temperature": get_temperature,
    "get_business_hours": get_business_hours,
    "calculate": calculate,
}


def execute_tool_call(function_name: str, arguments: dict[str, Any]) -> dict:
    """Execute one registered tool call and return the function result as JSON-like dict."""
    function = TOOL_FUNCTIONS.get(function_name)
    if function is None:
        return {
            "error": "Tool not found",
            "tool": function_name,
        }

    try:
        return function(**arguments)
    except TypeError as error:
        return {
            "error": "Invalid tool arguments",
            "tool": function_name,
            "details": str(error),
        }


# Step 4: Build final answers strictly from tool outputs.
def build_grounded_answer_from_tool(tool_name: str, tool_result: dict) -> str:
    """Create a final user-facing sentence using only tool result fields."""
    if "error" in tool_result:
        return f"{tool_name}: {tool_result['error']}"

    if tool_name == "get_employee_information":
        return (
            f"Employee {tool_result.get('employee_id', 'N/A')} is "
            f"{tool_result.get('name', 'Unknown')} from "
            f"{tool_result.get('department', 'Unknown')} department."
        )

    if tool_name == "get_ticket_status":
        return (
            f"Ticket {tool_result.get('ticket_id', 'N/A')} is "
            f"{tool_result.get('status', 'Unknown')} with "
            f"{tool_result.get('priority', 'Unknown')} priority."
        )

    if tool_name == "search_knowledge_base":
        return f"Knowledge base result: {tool_result.get('article', 'No article found')}."

    if tool_name == "get_temperature":
        return (
            f"Temperature in {tool_result.get('city', 'Unknown city')} is "
            f"{tool_result.get('temperature_c', 'N/A')} C."
        )

    if tool_name == "get_business_hours":
        return (
            f"{tool_result.get('service', 'Service')} business hours: "
            f"{tool_result.get('hours', 'N/A')}."
        )

    if tool_name == "calculate":
        return (
            f"Calculation result for {tool_result.get('expression', 'expression')} is "
            f"{tool_result.get('result', 'N/A')}."
        )

    return json.dumps(tool_result)


# Step 3 + Step 5: Chat interface with tool calling and structured output.
def answer_question(user_question: str) -> dict[str, Any]:
    """Answer a user question using tool calling with Groq.
    
    This function:
    1. Sends the user question + tool definitions to Groq.
    2. Lets Groq decide which tool to call (if any).
    3. Executes the selected tool and captures the result.
    4. Builds the final response strictly from tool outputs (Step 4).
    5. Returns a structured JSON-like dict (Step 5).
    """
    # Load API key
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise EnvironmentError(
            "GROQ_API_KEY environment variable is not set. "
            "Please add your key to the .env file."
        )
    
    # Initialize Groq client
    client = Groq(api_key=groq_api_key)
    
    # Step 3.1: Send user question + tools to Groq
    # Groq will decide which tool to call or answer directly.
    messages = [
        {
            "role": "system",
            "content": (
                "You are an assistant that decides when to call tools. "
                "If the user asks for multiple data points, call all needed tools in the same turn. "
                "Use tools for business facts (employees, tickets, weather, hours, calculations). "
                "Only answer directly when no tool is needed."
            ),
        },
        {
            "role": "user",
            "content": user_question,
        }
    ]
    
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        tools=TOOLS,
        temperature=0,  # Deterministic for reliable tool calling
    )
    
    # Step 3.2: Check if Groq decided to call a tool or answer directly
    assistant_message = response.choices[0].message
    
    # If Groq decides no tool is needed, return structured direct-answer payload.
    if not assistant_message.tool_calls:
        return {
            "tool_used": None,
            "answer": assistant_message.content or "I couldn't generate a response.",
            "tool_outputs": [],
            "response_source": "llm_direct",
        }
    
    # Step 3.3: Execute the tool call(s) selected by Groq. Extract function name & arguments
    tool_results = []
    for tool_call in assistant_message.tool_calls:
        tool_name = tool_call.function.name
        tool_args = json.loads(tool_call.function.arguments)
        tool_result = execute_tool_call(tool_name, tool_args)
        tool_results.append({
            "tool_name": tool_name,
            "tool_args": tool_args,
            "tool_result": tool_result,
        })
    
    # Step 4: Final answer is composed directly from tool outputs.
    answer_parts = [
        build_grounded_answer_from_tool(result["tool_name"], result["tool_result"])
        for result in tool_results
    ]
    used_tools = [result["tool_name"] for result in tool_results]

    return {
        "tool_used": used_tools[0] if len(used_tools) == 1 else used_tools,
        "answer": " ".join(answer_parts),
        "tool_outputs": [result["tool_result"] for result in tool_results],
        "response_source": "tool_call",
    }


def main() -> None:
    """Quick local validation for Step 1 + Step 2 + Step 3 + Step 5 setup."""
    # Initial Step 1 & Step 2 tests (kept for reference)
    # print(get_employee_information("1001"))
    # print(get_ticket_status("INC-12345"))
    # print(search_knowledge_base("password"))
    # print(get_temperature("Monterrey"))
    # print(get_business_hours("it_helpdesk"))
    # print(execute_tool_call("get_ticket_status", {"ticket_id": "INC-12345"}))
    print("=" * 80)
    print("STEP 1 & 2: Configuration and Tool Registry")
    print("=" * 80)
    print("Model configured for future steps:", MODEL_NAME)
    print("Registered tools:", [tool["function"]["name"] for tool in TOOLS])
    print()
    
    print("=" * 80)
    print("STEP 3 + STEP 5: Tool Calling + Structured JSON Output")
    print("=" * 80)
    
    # Test 1: Question that requires a tool
    print("\nTest 1: Tool-required question")
    print("User Question: What is the status of ticket INC-12345?")
    try:
        answer = answer_question("What is the status of ticket INC-12345?")
        print("Assistant JSON Response:")
        print(json.dumps(answer, indent=2))
    except EnvironmentError as error:
        print(f"ERROR: {error}")
    
    # Test 2: Question that does NOT require a tool
    print("\nTest 2: Direct answer (no tool needed)")
    print("User Question: What is artificial intelligence?")
    try:
        answer = answer_question("What is artificial intelligence?")
        print("Assistant JSON Response:")
        print(json.dumps(answer, indent=2))
    except EnvironmentError as error:
        print(f"ERROR: {error}")

    # Test 3: Multi-tool question in one prompt
    print("\nTest 3: Multiple tools in one question")
    #print("User Question: What's the temperature in Monterrey and who is employee 1002?")
    print("User Question: What's the addition of the temperatures of Monterrey, Mexico City and Guadalajara?")
    try:
        answer = answer_question("What's the addition of the temperatures of Monterrey, Mexico City and Guadalajara?")
        print("Assistant JSON Response:")
        print(json.dumps(answer, indent=2))
    except EnvironmentError as error:
        print(f"ERROR: {error}")

    # Test 4: Calculator tool question
    print("\nTest 4: Calculator tool")
    print("User Question: Calculate (12 + 3) * 4")
    try:
        answer = answer_question("Calculate (12 + 3) * 4")
        print("Assistant JSON Response:")
        print(json.dumps(answer, indent=2))
    except EnvironmentError as error:
        print(f"ERROR: {error}")


if __name__ == "__main__":
    main()