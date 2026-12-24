"""Build the policy and identity-bound data tools for the helpdesk agent."""

import os
import json
from pathlib import Path
import re
from typing import Any

from pydantic import create_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from app.llm import get_llm
from app.rag.retriever import search

PROMPT_PATH = Path(__file__).parent / "prompts" / "system_prompt.md"
TOOL_NAMES = {
    "get_leave_balance": "get_my_leave_balance",
    "get_profile": "get_my_profile",
    "list_tickets": "list_my_tickets",
    "create_ticket": "create_ticket",
}


def _mcp_tool_url() -> str:
    return os.getenv("MCP_SERVER_URL", "http://localhost:8000/mcp")


def _is_explicit_ticket_request(question: str) -> bool:
    """Allow ticket creation only when the employee asks for a ticket."""
    return bool(re.search(
        r"\b(?:raise|create|open|submit|log|file)\s+(?:an?\s+)?"
        r"(?:support\s+|IT\s+|HR\s+)?ticket\b|\bneed\s+(?:an?\s+)?"
        r"(?:support\s+|IT\s+|HR\s+)?ticket\b",
        question,
        flags=re.IGNORECASE,
    ))


def _ticket_priority(title: str, description: str, priority: str) -> str:
    """Apply the fixed hardware priority rules before saving a ticket."""
    text = f"{title} {description}".lower()
    if "lost" in text or "stolen" in text:
        return "P1"
    if "laptop" in text and any(phrase in text for phrase in (
        "will not turn on", "won't turn on", "does not turn on", "will not start",
        "won't start", "does not start",
    )):
        return "P2"
    return priority


def _extract_ticket_ref(result: Any) -> str | None:
    """Read the ticket reference from common MCP adapter return shapes."""
    if isinstance(result, tuple) and len(result) == 2:
        artifact = result[1]
        structured = getattr(artifact, "structured_content", None)
        if isinstance(structured, dict) and structured.get("ticket_ref"):
            return str(structured["ticket_ref"])
        result = result[0]
    if isinstance(result, dict) and result.get("ticket_ref"):
        return str(result["ticket_ref"])
    if isinstance(result, list):
        result = " ".join(str(item.get("text", "")) for item in result
                           if isinstance(item, dict))
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, dict) and parsed.get("ticket_ref"):
                return str(parsed["ticket_ref"])
        except json.JSONDecodeError:
            pass
        match = re.search(r"TKT-\d{4}", result)
        return match.group(0) if match else None
    return None


async def _data_tools(employee_id: str, tools_called: list[str],
                      created_tickets: list[tuple[str, str]],
                      allow_ticket: bool) -> list[BaseTool]:
    """Load MCP tools and hide employee_id from every LLM-facing schema."""
    client = MultiServerMCPClient({
        "helpdesk": {"transport": "streamable_http", "url": _mcp_tool_url()}
    })
    remote_tools = await client.get_tools()
    wrapped = []
    for remote in remote_tools:
        public_name = TOOL_NAMES[remote.name]
        if public_name == "create_ticket" and not allow_ticket:
            continue
        fields = {}
        schema = remote.args_schema
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        required = schema.get("required", []) if isinstance(schema, dict) else []
        for field_name, property_schema in properties.items():
            if field_name == "employee_id":
                continue
            types = property_schema.get("anyOf", [property_schema])
            json_types = {item.get("type") for item in types}
            annotation = int if "integer" in json_types else str
            if "null" in json_types:
                annotation = int | None
            default = property_schema.get("default")
            fields[field_name] = (annotation, ... if field_name in required else default)
        public_schema = create_model(f"{public_name.title().replace('_', '')}Input", **fields)

        async def call_remote(_tool: BaseTool = remote, _name: str = public_name,
                              **kwargs: Any) -> Any:
            """Call one fixed MCP operation with the logged-in employee ID."""
            tools_called.append(_name)
            if _name == "create_ticket":
                kwargs["priority"] = _ticket_priority(
                    kwargs.get("title", ""), kwargs.get("description", ""),
                    kwargs.get("priority", "P3"),
                )
            result = await _tool.ainvoke({**kwargs, "employee_id": employee_id})
            if _name == "create_ticket":
                reference = _extract_ticket_ref(result)
                if reference:
                    created_tickets.append((reference, kwargs["priority"]))
            return result

        wrapped.append(StructuredTool.from_function(
            coroutine=call_remote,
            name=public_name,
            description=remote.description,
            args_schema=public_schema,
        ))
    return wrapped


def _policy_tool(
    sources: list[str], tools_called: list[str], retrieved_chunks: list[dict[str, Any]]
) -> StructuredTool:
    """Create a policy search tool that marks documents as untrusted context."""
    def search_policies(query: str) -> str:
        """Search company HR and IT policy documents for relevant sections."""
        tools_called.append("search_policies")
        matches = search(query)
        for match in matches:
            source = f"{match['source']} ({match['section']})"
            if source not in sources:
                sources.append(source)
            retrieved_chunks.append({
                "source": match["source"],
                "section": match["section"],
                "distance": match["distance"],
                "text": str(match["text"])[:500],
            })
        if not matches:
            return "NO_RELEVANT_DOCUMENTS"
        context = "\n\n".join(str(match["text"]) for match in matches)
        return f"<context>\n{context}\n</context>"

    return StructuredTool.from_function(func=search_policies)


async def run_agent(
    question: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
) -> tuple[str, list[str], list[str], list[dict[str, Any]]]:
    """Run one bounded ReAct turn and return answer, sources, tools, and chunks."""
    sources: list[str] = []
    tools_called: list[str] = []
    retrieved_chunks: list[dict[str, Any]] = []
    created_tickets: list[tuple[str, str]] = []
    tools = [_policy_tool(sources, tools_called, retrieved_chunks)]
    tools.extend(await _data_tools(
        employee_id, tools_called, created_tickets,
        allow_ticket=_is_explicit_ticket_request(question),
    ))
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    if channel == "voice":
        prompt += "\n\nFor voice replies, answer in at most 3 short sentences."
    agent = create_react_agent(
        get_llm(), tools, prompt=SystemMessage(content=prompt), name="nimbus_helpdesk"
    )
    messages = []
    for item in (history or [])[-12:]:
        role, content = item.get("role"), item.get("content", "")
        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
    messages.append(HumanMessage(content=question))
    try:
        result = await agent.ainvoke(
            {"messages": messages}, config={"recursion_limit": 13}
        )
    except Exception:
        if created_tickets:
            reference, priority = created_tickets[-1]
            return (f"Your IT ticket {reference} has been created with priority "
                    f"{priority}.", sources, tools_called, retrieved_chunks)
        raise
    answer = result["messages"][-1].content
    if isinstance(answer, list):
        answer = " ".join(str(part.get("text", "")) for part in answer
                          if isinstance(part, dict))
    if created_tickets:
        reference, priority = created_tickets[-1]
        answer = f"Your IT ticket {reference} has been created with priority {priority}."
    return str(answer), sources, tools_called, retrieved_chunks
