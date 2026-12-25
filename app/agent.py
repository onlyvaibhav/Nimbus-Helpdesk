"""Build the policy and identity-bound data tools for the helpdesk agent."""

import os
import json
from pathlib import Path
import re
from typing import Any, Awaitable, Callable

from pydantic import create_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, StructuredTool
from langchain_core.runnables import RunnableLambda
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

from app.llm import get_named_llm_candidates, _tag_provider
from app.rag.retriever import search

PROMPT_PATH = Path(__file__).parent / "prompts" / "system_prompt.md"
TOOL_NAMES = {
    "get_leave_balance": "get_my_leave_balance",
    "get_profile": "get_my_profile",
    "list_tickets": "list_my_tickets",
    "create_ticket": "create_ticket",
}
TICKET_CLARIFICATION = (
    "Before I create the ticket, what exactly is the issue? "
    "Please include what you were doing, any error message, and when it started."
)


_cached_remote_tools: list[BaseTool] | None = None


def _mcp_tool_url() -> str:
    return os.getenv("MCP_SERVER_URL", "http://localhost:8000/mcp")


def _is_explicit_ticket_request(question: str) -> bool:
    """Allow ticket creation when the employee asks to raise a ticket or complaint."""
    return bool(re.search(
        r"\b(?:raise|create|open|submit|log|file|register|report)\s+(?:an?\s+)?"
        r"(?:support\s+|IT\s+|HR\s+)?(?:ticket|complaint|complain|issue)\b|\bneed\s+(?:an?\s+)?"
        r"(?:support\s+|IT\s+|HR\s+)?(?:ticket|complaint)\b",
        question,
        flags=re.IGNORECASE,
    ))


def _has_ticket_details(question: str) -> bool:
    """Require a symptom or a clear request before creating a support ticket."""
    return bool(re.search(
        r"\b(?:won't|will not|can't|cannot|unable|broken|damaged|lost|stolen|"
        r"error|fail(?:s|ed|ing)?|not working|disconnect(?:ed|s)?|slow|"
        r"overheat(?:s|ed|ing)?|crash(?:es|ed|ing)?|blue screen|black screen|"
        r"blank|stuck|boot|freeze|frozen|hang(?:s|ing)?|noise|loud|fan|"
        r"turn on|turn off|shut ?down|reboot|restart|flicker|battery|charg(?:e|ing)|"
        r"request|need|replace|repair|install|reset|doesn't|does not)\b",
        question,
        flags=re.IGNORECASE,
    ))


def _is_ticket_followup(question: str, history: list[dict[str, str]] | None) -> bool:
    """Recognize a reply to a ticket clarification using the earlier request."""
    if not history:
        return False
    previous_user_requested = any(
        item.get("role") == "user" and _is_explicit_ticket_request(item.get("content", ""))
        for item in history[-4:]
    )
    latest = history[-1]
    return bool(
        previous_user_requested
        and latest.get("role") == "assistant"
        and latest.get("content") == TICKET_CLARIFICATION
        and (_has_ticket_details(question)
             or re.search(r"\bmy ticket (?:raised|created|please)\b", question, re.I))
    )


def _provider_marker(used_provider: list[str], provider: str) -> RunnableLambda:
    """Record the model that returned successfully and tag its message."""
    def mark(message: Any) -> Any:
        used_provider[:] = [provider]
        return _tag_provider(message, provider)

    return RunnableLambda(mark)


def _ticket_priority(title: str, description: str, priority: str) -> str:
    """Apply the fixed hardware priority rules before saving a ticket."""
    text = f"{title} {description}".lower()
    if "lost" in text or "stolen" in text:
        return "P1"
    if "laptop" in text and any(phrase in text for phrase in (
        "will not turn on", "won't turn on", "does not turn on", "will not start",
        "won't start", "does not start", "won't boot", "will not boot",
        "does not boot", "black screen", "blank screen",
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
                      allow_ticket: bool,
                      event_callback: Callable[[dict[str, str]], Awaitable[None]] | None = None
                      ) -> list[BaseTool]:
    """Load MCP tools (cached) and hide employee_id from every LLM-facing schema."""
    global _cached_remote_tools
    if _cached_remote_tools is None:
        client = MultiServerMCPClient({
            "helpdesk": {"transport": "streamable_http", "url": _mcp_tool_url()}
        })
        _cached_remote_tools = await client.get_tools()
    remote_tools = _cached_remote_tools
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
            if event_callback:
                labels = {
                    "get_my_leave_balance": "Looking up your leave balance…",
                    "get_my_profile": "Looking up your HR profile…",
                    "list_my_tickets": "Checking your existing tickets…",
                    "create_ticket": "Creating your support ticket…",
                }
                await event_callback({"type": "status", "text": labels.get(_name, "Checking your records…")})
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
    sources: list[str], tools_called: list[str], retrieved_chunks: list[dict[str, Any]],
    event_callback: Callable[[dict[str, str]], Awaitable[None]] | None = None,
) -> StructuredTool:
    """Create a policy search tool that marks documents as untrusted context."""
    async def search_policies(query: str) -> str:
        """Search company HR and IT policy documents for relevant sections."""
        tools_called.append("search_policies")
        if event_callback:
            await event_callback({"type": "status", "text": "Searching company policies…"})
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

    return StructuredTool.from_function(coroutine=search_policies)


async def run_agent(
    question: str,
    employee_id: str,
    history: list[dict[str, str]] | None = None,
    channel: str = "text",
    event_callback: Callable[[dict[str, str]], Awaitable[None]] | None = None,
) -> tuple[str, list[str], list[str], list[dict[str, Any]], str]:
    """Run one bounded ReAct turn and return answer, sources, tools, and chunks."""
    sources: list[str] = []
    tools_called: list[str] = []
    retrieved_chunks: list[dict[str, Any]] = []
    created_tickets: list[tuple[str, str]] = []
    explicit_request = _is_explicit_ticket_request(question)
    ticket_followup = _is_ticket_followup(question, history)
    if explicit_request and not _has_ticket_details(question):
        return TICKET_CLARIFICATION, sources, tools_called, retrieved_chunks, ""
    tools = [_policy_tool(sources, tools_called, retrieved_chunks, event_callback)]
    tools.extend(await _data_tools(
        employee_id, tools_called, created_tickets,
        allow_ticket=explicit_request or ticket_followup,
        event_callback=event_callback,
    ))
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    if ticket_followup:
        prompt += (
            "\n\nTicket follow-up: the employee already asked to raise this ticket and has now provided details. "
            "Call create_ticket combining the original request and these details into the description. "
            "Choose a short, specific title describing the issue (not a generic title). "
            "Use category IT unless it is an HR issue, and choose priority per policy. "
            "Do not list existing tickets or ask again."
        )
    if channel == "voice":
        prompt += (
            "\n\nVoice style: talk like a warm, helpful coworker in a quick chat. "
            "Use natural contractions (you're, don't, I've), keep it to 2-3 short spoken sentences, "
            "never use bullet lists or markdown, and don't read out headings or raw file names."
        )
    used_provider: list[str] = []
    bound_models = [
        model.bind_tools(tools)
        | _provider_marker(used_provider, provider)
        for provider, model in get_named_llm_candidates()
    ]
    model_with_fallbacks = (
        bound_models[0]
        if len(bound_models) == 1
        else bound_models[0].with_fallbacks(
            bound_models[1:], exceptions_to_handle=(Exception,)
        )
    )

    async def choose_model(_state: Any, _runtime: Any) -> Any:
        """Give LangGraph one tool-bound model chain in provider priority order."""
        return model_with_fallbacks

    agent = create_react_agent(
        choose_model, tools, prompt=SystemMessage(content=prompt), name="nimbus_helpdesk"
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
        if event_callback:
            result = None
            async for mode, data in agent.astream(
                {"messages": messages},
                config={"recursion_limit": 13},
                stream_mode=["messages", "values"],
                version="v1",
            ):
                if mode == "messages":
                    chunk, metadata = data
                    content = chunk.content
                    if (metadata.get("langgraph_node") == "agent" and content
                            and not getattr(chunk, "tool_call_chunks", [])):
                        if isinstance(content, str):
                            await event_callback({"type": "chunk", "text": content})
                        elif isinstance(content, list):
                            text = "".join(
                                str(part.get("text", "")) for part in content
                                if isinstance(part, dict)
                            )
                            if text:
                                await event_callback({"type": "chunk", "text": text})
                elif mode == "values":
                    result = data
            if result is None:
                raise RuntimeError("Agent stream ended without a final state")
        else:
            result = await agent.ainvoke(
                {"messages": messages}, config={"recursion_limit": 13}
            )
    except Exception:
        if created_tickets:
            reference, priority = created_tickets[-1]
            return (f"Your IT ticket {reference} has been created with priority "
                    f"{priority}.", sources, tools_called, retrieved_chunks,
                    used_provider[-1] if used_provider else "")
        raise
    answer = result["messages"][-1].content
    if isinstance(answer, list):
        answer = " ".join(str(part.get("text", "")) for part in answer
                          if isinstance(part, dict))
    if created_tickets:
        reference, priority = created_tickets[-1]
        answer = f"Your IT ticket {reference} has been created with priority {priority}."
    return str(answer), sources, tools_called, retrieved_chunks, used_provider[-1] if used_provider else ""
