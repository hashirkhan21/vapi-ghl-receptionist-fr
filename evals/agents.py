"""Ways to produce a transcript for a scripted call.

- OpenAIChatAgent: the real French prompt and tool specs against an OpenAI chat model (the
  model in the Vapi config), with tools executed by the same code the webhook runs. This tests
  the brain of the agent: triage, tool choice and wording. Not voice, speech-to-text or audio.
- ReplayAgent: scores transcripts you already have (hand-written samples, or calls exported
  from Vapi) without any API key. Tool results are filled in by running the real tools.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

from app.prompt import first_message, render
from app.tools import TOOL_SPECS, TRANSFER_SPEC
from evals.harness import Harness


def _harness(scenario: dict[str, Any]) -> Harness:
    return Harness(fail=set(scenario.get("crm_fail", [])))


class OpenAIChatAgent:
    max_tool_rounds = 4

    def __init__(self, api_key: str | None = None, model: str | None = None, base_url: str | None = None,
                 client: httpx.Client | None = None) -> None:
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("EVAL_MODEL", "gpt-4.1-mini")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.client = client or httpx.Client(timeout=60)
        self.tools = [{"type": "function", "function": spec} for spec in TOOL_SPECS + [TRANSFER_SPEC]]

    def _complete(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        resp = self.client.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "messages": messages, "tools": self.tools, "temperature": 0.3},
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]

    def run(self, scenario: dict[str, Any]) -> list[dict[str, Any]]:
        h = _harness(scenario)
        hello = first_message(h.client)
        messages: list[dict[str, Any]] = [{"role": "system", "content": render(h.client)}, {"role": "assistant", "content": hello}]
        transcript: list[dict[str, Any]] = [{"role": "assistant", "text": hello}]
        for line in scenario["caller"]:
            messages.append({"role": "user", "content": line})
            transcript.append({"role": "user", "text": line})
            transferred = False
            for _ in range(self.max_tool_rounds + 1):
                msg = self._complete(messages)
                calls = msg.get("tool_calls") or []
                text = msg.get("content") or ""
                messages.append({"role": "assistant", "content": text or None, **({"tool_calls": calls} if calls else {})})
                if text:
                    transcript.append({"role": "assistant", "text": text})
                if not calls:
                    break
                for call in calls:
                    name = call["function"]["name"]
                    try:
                        args = json.loads(call["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    result = h.execute(name, args)
                    transferred = transferred or name == "transferCall"
                    transcript.append({"role": "tool", "name": name, "args": args, "result": result})
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
                if transferred:
                    break
            if transferred:
                break  # the call has left the agent
        return transcript


class ReplayAgent:
    """Reads {"scenario_id": [events...]} and fills in tool results by running the real tools."""

    def __init__(self, path: Path) -> None:
        self.transcripts = json.loads(Path(path).read_text(encoding="utf-8"))

    def run(self, scenario: dict[str, Any]) -> list[dict[str, Any]]:
        events = self.transcripts.get(scenario["id"])
        if events is None:
            raise KeyError(f"no recorded transcript for {scenario['id']}")
        h = _harness(scenario)
        out = []
        for e in events:
            if e["role"] == "tool" and "result" not in e:
                e = {**e, "result": h.execute(e["name"], e.get("args") or {})}
            out.append(e)
        return out
