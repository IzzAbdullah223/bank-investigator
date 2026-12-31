"""Runs one agent: a model that asks for tools until it can fill in its report. Every member of the team uses this."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware, wrap_tool_call
from langchain.agents.structured_output import ProviderStrategy
from langchain_anthropic import ChatAnthropic
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware
from pydantic import BaseModel

from .tools import TOOLS

PRICES = {  # US dollars per million tokens: (input, output, input read from the cache)
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-opus-5-6": (4.00, 20.00, 0.20),
}
CACHE_WRITE = 1.25  # saving text in the cache costs 25% more than normal input
MAX_MODEL_CALLS = 20


@dataclass
class AgentRun:
    agent: str
    output: BaseModel | None = None
    steps: list[dict] = field(default_factory=list)
    seen: set[int] = field(default_factory=set)  # every payment id that appeared in a tool result
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0


def run_agent(agent: str, instructions: str, question: str, schema: type[BaseModel], model: str,
              tools: list = TOOLS, emit: Callable[[dict], None] = lambda event: None, notes: dict[int, str] | None = None) -> AgentRun:
    """Run one agent to the end. `emit` is called with each step, so somebody can watch. `notes`: payment id -> what the sender wrote."""
    worker = create_agent(
        ChatAnthropic(model=model, max_tokens=16000, effort="medium", timeout=120, max_retries=2),
        tools=tools,
        system_prompt=instructions,
        response_format=ProviderStrategy(schema),
        middleware=[
            ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end"),
            AnthropicPromptCachingMiddleware(),  # each call repeats the whole conversation: pay full price only once
            *([show_notes(notes)] if notes else []),
        ],
    )
    run = AgentRun(agent)
    started = time.time()
    for update in worker.stream({"messages": [{"role": "user", "content": question}]}, stream_mode="updates"):
        for change in update.values():
            for message in (change or {}).get("messages", []):
                if message.type == "ai":
                    add_usage(run, message.usage_metadata or {}, model)
                    for call in message.tool_calls:
                        run.steps.append({"agent": agent, "tool": call["name"], "input": call["args"]})
                        emit({"type": "tool_call", "agent": agent, "id": call["id"], "tool": call["name"], "input": call["args"]})
                elif message.type == "tool":
                    run.seen |= payment_ids_in(message.text)
                    emit(tool_result_event(agent, message.tool_call_id, message.text))
            run.output = (change or {}).get("structured_response") or run.output
    run.seconds = time.time() - started
    return run


def show_notes(notes: dict[int, str]) -> AgentMiddleware:
    """Adds what senders wrote on their payments to every tool result. Strangers write these notes, so they can be lies or attacks."""

    @wrap_tool_call
    def add_notes(request, handler):
        message = handler(request)
        try:
            result = json.loads(message.text)
        except json.JSONDecodeError:  # a tool error is plain text
            return message
        for payment in payments_in(result):
            if payment["payment_id"] in notes:
                payment["note_from_sender"] = notes[payment["payment_id"]]
        return message.model_copy(update={"content": json.dumps(result)})

    return add_notes


def add_usage(run: AgentRun, usage: dict, model: str) -> None:
    details = usage.get("input_token_details") or {}
    read = details.get("cache_read") or 0
    written = sum(details.get(k) or 0 for k in ("cache_creation", "ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"))
    total_in, total_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    price_in, price_out, price_read = PRICES[model]
    run.model_calls += 1
    run.input_tokens += total_in
    run.output_tokens += total_out
    run.cost_usd += ((total_in - read - written) * price_in + written * price_in * CACHE_WRITE
                     + read * price_read + total_out * price_out) / 1_000_000


def payments_in(value: object) -> list[dict]:
    """Every payment inside a tool result, however deep it is. The money map is drawn from these."""
    if isinstance(value, list):
        return [p for item in value for p in payments_in(item)]
    if isinstance(value, dict):
        return [value] if {"payment_id", "from", "to"} <= value.keys() else payments_in(list(value.values()))
    return []


def payment_ids_in(text: str) -> set[int]:
    ids = {int(i) for i in re.findall(r'"payment_id": (\d+)', text)}
    for group in re.findall(r'"payment_ids": (\[[\d, ]*\])', text):
        ids |= set(json.loads(group))
    return ids


def tool_result_event(agent: str, call_id: str, text: str) -> dict:
    try:
        payments = payments_in(json.loads(text))
    except json.JSONDecodeError:  # a tool error is plain text
        payments = []
    unique = {p["payment_id"]: p for p in payments}
    return {"type": "tool_result", "agent": agent, "id": call_id, "payments": list(unique.values())}
