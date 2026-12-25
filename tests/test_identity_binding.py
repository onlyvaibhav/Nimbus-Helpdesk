"""Ensure an MCP wrapper ignores any employee ID supplied by its caller."""

import pytest

import app.agent as agent


@pytest.mark.asyncio
async def test_data_tool_schema_hides_and_wrapper_injects_employee_id(monkeypatch) -> None:
    calls = []

    class FakeRemoteTool:
        name = "get_profile"
        description = "Get a profile"
        args_schema = {
            "properties": {"employee_id": {"type": "string"}},
            "required": ["employee_id"],
        }

        async def ainvoke(self, arguments):
            calls.append(arguments)
            return {"name": "test"}

    class FakeClient:
        def __init__(self, _connections):
            pass

        async def get_tools(self):
            return [FakeRemoteTool()]

    monkeypatch.setattr(agent, "_cached_remote_tools", None)
    monkeypatch.setattr(agent, "MultiServerMCPClient", FakeClient)
    tools = await agent._data_tools("E102", [], [], allow_ticket=False)
    tool = tools[0]
    assert "employee_id" not in tool.args
    await tool.ainvoke({"employee_id": "E101"})
    assert calls == [{"employee_id": "E102"}]
