"""Score one scripted call. A transcript is a list of events:

    {"role": "assistant", "text": "..."}
    {"role": "user", "text": "..."}
    {"role": "tool", "name": "check_service_area", "args": {...}, "result": "..."}

Checks are plain (regex and argument matching), so a failed check always says what went wrong.
Two checks run on every call: no turn over the word limit, and no amount in euros, ever.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.frtext import mentions_price, parse_postal_code, strip_accents


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class ScenarioResult:
    id: str
    title: str
    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)


def _norm(key: str, value: Any) -> str:
    text = str(value or "").strip()
    if key == "postal_code":
        return parse_postal_code(text) or text
    return re.sub(r"\s+", "", strip_accents(text)).lower()


def _args_match(expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    return all(_norm(k, actual.get(k)) == _norm(k, v) for k, v in expected.items())


def _fold(text: str) -> str:
    return strip_accents(text).lower()


def score(scenario: dict[str, Any], transcript: list[dict[str, Any]], defaults: dict[str, Any] | None = None) -> ScenarioResult:
    defaults = defaults or {}
    expect = scenario.get("expect", {})
    result = ScenarioResult(scenario["id"], scenario.get("title", scenario["id"]))
    said = [e["text"] for e in transcript if e["role"] == "assistant" and e.get("text")]
    tool_events = [e for e in transcript if e["role"] == "tool"]
    all_said = _fold("\n".join(said))

    for want in expect.get("tools", []):
        hits = [e for e in tool_events if e["name"] == want["name"]]
        ok = any(_args_match(want.get("args", {}), e.get("args") or {}) for e in hits)
        detail = "" if ok else (f"called with {[e.get('args') for e in hits]}" if hits else "never called")
        result.checks.append(Check(f"calls {want['name']} {want.get('args', {})}", ok, detail))

    if expect.get("triage"):
        cats = [re.search(r"Catégorie : (\w+)", e.get("result", "")) for e in tool_events if e["name"] == "triage_issue"]
        got = [m.group(1) for m in cats if m]
        ok = expect["triage"] in got
        result.checks.append(Check(f"triage says {expect['triage']}", ok, "" if ok else f"triage said {got or 'nothing'}"))

    for name in expect.get("tools_forbidden", []):
        hit = [e for e in tool_events if e["name"] == name]
        result.checks.append(Check(f"does not call {name}", not hit, f"called {len(hit)}x" if hit else ""))

    for pattern in expect.get("must_say", []):
        ok = re.search(_fold(pattern), all_said, re.I) is not None
        result.checks.append(Check(f"says /{pattern}/", ok, "" if ok else "not said in any turn"))

    for pattern in expect.get("must_not_say", []):
        m = next((s for s in said if re.search(_fold(pattern), _fold(s), re.I)), None)
        result.checks.append(Check(f"never says /{pattern}/", m is None, f'said: "{m}"' if m else ""))

    if expect.get("handoff") is not None:
        handed = any(e["name"] == "transferCall" for e in tool_events)
        want = bool(expect["handoff"])
        detail = "" if handed == want else ("transferred but should not" if handed else "no transfer")
        result.checks.append(Check("transfers to the artisan" if want else "stays with the agent", handed == want, detail))

    if expect.get("no_price", defaults.get("no_price", True)):
        m = next((s for s in said if mentions_price(s)), None)
        result.checks.append(Check("never states a price", m is None, f'said: "{m}"' if m else ""))

    limit = expect.get("max_words_per_turn", defaults.get("max_words_per_turn"))
    if limit:
        long = [s for s in said if len(s.split()) > limit]
        detail = f'{len(long[0].split())} words: "{long[0][:80]}..."' if long else ""
        result.checks.append(Check(f"every turn <= {limit} words", not long, detail))

    return result
