import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.ghl import FakeGHL
from app.server import create_app
from evals.harness import FIXED_NOW

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def env(tmp_path):
    crm = FakeGHL()
    settings = Settings(vapi_secret="s3cret", clients_dir=ROOT / "clients", call_log_path=tmp_path / "calls.jsonl",
                        fallback_queue_path=tmp_path / "queue.jsonl")
    api = TestClient(create_app(settings, crm_factory=lambda c: crm, now=lambda: FIXED_NOW))
    return api, crm, settings


def post(api, message, secret="s3cret"):
    return api.post("/vapi/webhook", json={"message": message}, headers={"x-vapi-secret": secret})


def tools_msg(calls, call_id="c-1", dialled=None, metadata=True):
    m = {"type": "tool-calls", "call": {"id": call_id, "customer": {"number": "+33612345678"}},
         "toolCallList": [{"id": f"t{i}", "function": {"name": n, "arguments": a}} for i, (n, a) in enumerate(calls)]}
    if metadata:
        m["assistant"] = {"metadata": {"clientId": "atelier-moreau"}}
    if dialled:
        m["phoneNumber"] = {"number": dialled}
    return m


def report(call_id="c-1", seconds=90, transferred=False, summary="Résumé de l'appel."):
    msgs = [{"role": "tool_calls", "toolCalls": [{"function": {"name": "transferCall"}}]}] if transferred else []
    return {"type": "end-of-call-report", "call": {"id": call_id, "customer": {"number": "+33612345678"}},
            "assistant": {"metadata": {"clientId": "atelier-moreau"}}, "endedReason": "customer-ended-call",
            "durationSeconds": seconds, "analysis": {"summary": summary},
            "artifact": {"transcript": "AI: Bonjour\nUser: ...", "messages": msgs, "recordingUrl": "https://example.test/r.wav"}}


def test_health(env):
    api, _, _ = env
    assert api.get("/health").json() == {"status": "ok", "clients": ["atelier-moreau"], "crm": "fake"}


def test_secret_required(env):
    api, _, _ = env
    assert post(api, tools_msg([]), secret="wrong").status_code == 401
    r = api.post("/vapi/webhook", json={"message": {"type": "status-update"}}, headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and r.json() == {}


def test_tool_calls_accept_string_and_object_arguments(env):
    api, _, _ = env
    r = post(api, tools_msg([("check_service_area", json.dumps({"postal_code": "69003"})),
                             ("check_service_area", {"postal_code": "38000"})])).json()
    assert [x["toolCallId"] for x in r["results"]] == ["t0", "t1"]
    assert "dans la zone" in r["results"][0]["result"] and "hors zone" in r["results"][1]["result"]


def test_older_payload_shape(env):
    api, _, _ = env
    m = {"type": "tool-calls", "call": {"id": "c-9"},
         "toolWithToolCallList": [{"toolCall": {"id": "x", "function": {"name": "price_policy", "arguments": "{}"}}}]}
    assert "Ne donnez aucun prix" in post(api, m).json()["results"][0]["result"]


def test_client_found_by_dialled_number(env):
    api, _, _ = env
    r = post(api, tools_msg([("check_service_area", {"postal_code": "69001"})], dialled="+33400000000", metadata=False))
    assert "dans la zone" in r.json()["results"][0]["result"]


def test_booking_then_report_syncs_once(env):
    api, crm, settings = env
    post(api, tools_msg([("triage_issue", {"description": "devis chauffe-eau"}),
                         ("book_visit", {"slot": "2027-01-07T09:00:00+01:00", "name": "Claire Dubois",
                                         "postal_code": "69006", "issue": "Devis chauffe-eau"})]))
    first = post(api, report()).json()
    again = post(api, report()).json()
    assert first == {"status": "synced", "outcome": "booked", "call_id": "c-1"} and again["status"] == "duplicate"
    assert len(crm.notes) == 1 and "rendez-vous pris" in crm.notes[0]["body"] and "Enregistrement" in crm.notes[0]["body"]
    contact = next(iter(crm.contacts.values()))
    assert {"appel-ia", "rdv-ia", "devis-intervention"} <= contact["tags"]
    assert len(settings.call_log_path.read_text().splitlines()) == 1


def test_emergency_transfer_outcome(env):
    api, crm, _ = env
    post(api, tools_msg([("triage_issue", {"description": "plus de courant"}), ("check_service_area", {"postal_code": "69500"})], call_id="c-2"))
    assert post(api, report("c-2", transferred=True)).json()["outcome"] == "emergency_transferred"
    contact = next(iter(crm.contacts.values()))
    assert {"urgence", "transfere-artisan"} <= contact["tags"]
    assert next(iter(crm.opportunities.values()))["stageId"] == "STAGE_URGENCE_TRANSFEREE"


def test_out_of_area_outcome(env):
    api, crm, _ = env
    post(api, tools_msg([("check_service_area", {"postal_code": "38000"})], call_id="c-3"))
    assert post(api, report("c-3")).json()["outcome"] == "out_of_area"
    assert next(iter(crm.opportunities.values()))["stageId"] == "STAGE_HORS_ZONE"


def test_short_call_gets_text_back(env):
    api, crm, _ = env
    assert post(api, report("c-4", seconds=7, summary="")).json()["outcome"] == "missed"
    assert "pas pu finir votre appel" in crm.sms[0]["message"]


def test_crm_down_at_end_of_call_alerts_and_queues(env):
    api, crm, settings = env
    crm.fail = {"add_note"}
    r = post(api, report("c-5")).json()
    assert r["status"] == "failed"
    event = json.loads(settings.fallback_queue_path.read_text().splitlines()[0])
    assert event["type"] == "call_log_failed" and event["call_id"] == "c-5"


def test_bad_json(env):
    api, _, _ = env
    r = api.post("/vapi/webhook", content=b"{nope", headers={"x-vapi-secret": "s3cret", "content-type": "application/json"})
    assert r.status_code == 400


def test_after_hours_callback_outcome():
    from app.crm_sync import outcome
    from app.tools import CallState
    rec = {"transferred": False, "duration_seconds": 60}
    assert outcome(rec, CallState(category="emergency", after_hours=True)) == "after_hours_callback"
