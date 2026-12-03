import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from mcp_server.chat_agent import MAX_TOOL_ROUNDS, QuantVexChatAgent


def _resp(tool_calls=None, content=None):
    msg = MagicMock(tool_calls=tool_calls, content=content)
    msg.model_dump.return_value = {"role": "assistant", "content": content}
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _call():
    return SimpleNamespace(id="c1", function=SimpleNamespace(name="get_quote", arguments='{"symbol": "MSFT"}'))


def _agent(responses):
    agent = QuantVexChatAgent.__new__(QuantVexChatAgent)
    agent.model, agent.conversation_history = "m", []
    agent._system_prompt, agent._tools = "sys", [{"type": "function"}]
    agent.client = MagicMock()
    agent.client.chat.completions.create = AsyncMock(side_effect=responses)
    agent._execute_tool = AsyncMock(return_value={"ok": True})
    agent._is_clearly_out_of_scope = lambda m: False
    return agent


def test_tools_offered_on_every_round_until_text():
    agent = _agent([_resp([_call()]), _resp([_call()]), _resp(content="done")])
    assert asyncio.run(agent.chat("MSFT verdict?")) == "done"
    calls = agent.client.chat.completions.create.await_args_list
    assert len(calls) == 3 and all(c.kwargs["tools"] for c in calls)


def test_stops_after_max_rounds():
    agent = _agent([_resp([_call()])] * MAX_TOOL_ROUNDS)
    assert "could not finish" in asyncio.run(agent.chat("MSFT verdict?"))
    assert agent._execute_tool.await_count == MAX_TOOL_ROUNDS
