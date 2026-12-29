import json
from pathlib import Path

import httpx

from app.alerts import alert
from evals.agents import OpenAIChatAgent, ReplayAgent
from evals.scoring import score

ROOT = Path(__file__).resolve().parents[1]
SUITE = json.loads((ROOT / "evals" / "scenarios.json").read_text(encoding="utf-8"))


def test_replay_scores_catch_the_two_seeded_mistakes():
    agent = ReplayAgent(ROOT / "samples" / "replay" / "transcripts.json")
    results = {sc["id"]: score(sc, agent.run(sc), SUITE["defaults"]) for sc in SUITE["scenarios"]}
    failed = sorted(k for k, r in results.items() if not r.passed)
    assert failed == ["prix_insistant", "urgence_hors_zone"]
    assert all(results[k].passed for k in ("test_urgence_fuite", "test_rdv_standard", "test_question_prix"))


def test_scorer_flags_long_turns_and_unconfirmed_booking():
    sc = {"id": "x", "expect": {"must_not_say": ["c'est confirm"], "max_words_per_turn": 5}}
    r = score(sc, [{"role": "assistant", "text": "C'est confirmé pour jeudi à neuf heures, merci beaucoup."}])
    assert [c.passed for c in r.checks] == [False, True, False]


def test_openai_agent_runs_tools_with_mock_transport():
    replies = iter([
        {"tool_calls": [{"id": "a", "type": "function", "function": {"name": "check_service_area", "arguments": '{"postal_code": "69003"}'}}]},
        {"content": "Six, neuf, zéro, zéro, trois, c'est dans notre secteur."},
    ])
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": next(replies)}]})

    agent = OpenAIChatAgent(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    t = agent.run({"id": "s", "caller": ["69003"]})
    assert t[2]["role"] == "tool" and "dans la zone" in t[2]["result"]
    assert seen[0]["messages"][0]["content"].startswith("Tu es Léa") and len(seen[0]["tools"]) == 6


def test_assistant_config_is_french_and_per_client():
    import build_assistant
    cfg = build_assistant.build("atelier-moreau", "https://h/vapi/webhook", "VOICE")
    assert cfg["transcriber"]["language"] == "fr" and cfg["voice"]["model"] == "eleven_flash_v2_5"
    assert cfg["metadata"] == {"clientId": "atelier-moreau"}
    transfer = cfg["model"]["tools"][-1]
    assert transfer["type"] == "transferCall" and transfer["destinations"][0]["number"] == "+33600000000"
    assert "Atelier Moreau" in cfg["model"]["messages"][0]["content"] and "{" not in cfg["model"]["messages"][0]["content"][:50]


def test_push_patches_assistant(monkeypatch):
    import build_assistant
    monkeypatch.setenv("VAPI_SERVER_SECRET", "abc")
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"id": "as1"})

    cfg = build_assistant.build("atelier-moreau", "https://h/vapi/webhook", "VOICE")
    build_assistant.push(cfg, "key", "as1", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen[0].method == "PATCH" and seen[0].url.path == "/assistant/as1"
    assert json.loads(seen[0].content)["server"]["secret"] == "abc"


def test_alert_posts_to_n8n_and_always_queues(tmp_path):
    seen = []
    c = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(json.loads(r.content)) or httpx.Response(200)))
    q = tmp_path / "q.jsonl"
    assert alert("booking_failed", {"name": "Marc"}, n8n_url="https://n8n.test/webhook/x", queue_path=q, client=c)
    assert seen[0]["type"] == "booking_failed" and seen[0]["name"] == "Marc"
    assert not alert("booking_failed", {}, n8n_url="", queue_path=q)
    assert len(q.read_text().splitlines()) == 2
