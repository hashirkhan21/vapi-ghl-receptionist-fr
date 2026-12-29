import json
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.ghl import GHLClient, GHLError

TZ = ZoneInfo("Europe/Paris")


def client_with(handler):
    seen = []

    def wrapped(request):
        seen.append(request)
        return handler(request, len(seen))

    return GHLClient("tok", "loc1", client=httpx.Client(transport=httpx.MockTransport(wrapped)), backoff=0), seen


def test_upsert_contact_body_and_headers():
    g, seen = client_with(lambda r, n: httpx.Response(200, json={"contact": {"id": "c1"}, "new": True}))
    assert g.upsert_contact(name="Claire Dubois", phone="+33698765432", postal_code="69006", tags=["appel-ia"]) == "c1"
    r = seen[0]
    body = json.loads(r.content)
    assert r.url == "https://services.leadconnectorhq.com/contacts/upsert"
    assert r.headers["Authorization"] == "Bearer tok" and r.headers["Version"] == "2021-07-28"
    assert body["firstName"] == "Claire" and body["lastName"] == "Dubois" and body["locationId"] == "loc1"
    assert body["postalCode"] == "69006" and body["tags"] == ["appel-ia"]


def test_free_slots_parsing_and_calendar_version():
    payload = {"2027-01-07": {"slots": ["2027-01-07T09:00:00+01:00", "2027-01-07T18:00:00+01:00"]}, "traceId": "x"}
    g, seen = client_with(lambda r, n: httpx.Response(200, json=payload))
    start, end = datetime(2027, 1, 7, 8, tzinfo=TZ), datetime(2027, 1, 7, 12, tzinfo=TZ)
    assert g.free_slots("cal9", start, end, "Europe/Paris") == [datetime(2027, 1, 7, 9, tzinfo=TZ)]
    assert seen[0].url.path == "/calendars/cal9/free-slots" and seen[0].headers["Version"] == "2021-04-15"
    assert seen[0].url.params["timezone"] == "Europe/Paris"


def test_appointment_and_opportunity_bodies():
    g, seen = client_with(lambda r, n: httpx.Response(200, json={"id": "a1"}))
    s, e = datetime(2027, 1, 7, 9, tzinfo=TZ), datetime(2027, 1, 7, 10, tzinfo=TZ)
    g.create_appointment("cal9", "c1", s, e, "Devis - Claire", "12 rue Vauban")
    g.upsert_opportunity(pipeline_id="p1", stage_id="st1", contact_id="c1", name="Claire - devis")
    appt, opp = (json.loads(r.content) for r in seen)
    assert appt["startTime"] == "2027-01-07T09:00:00+01:00" and appt["calendarId"] == "cal9" and appt["address"] == "12 rue Vauban"
    assert seen[1].url.path == "/opportunities/upsert" and opp["pipelineStageId"] == "st1" and opp["status"] == "open"


def test_retries_5xx_then_succeeds():
    g, seen = client_with(lambda r, n: httpx.Response(503, text="busy") if n < 3 else httpx.Response(200, json={}))
    g.add_note("c1", "résumé")
    assert len(seen) == 3


def test_4xx_is_not_retried_and_carries_status():
    g, seen = client_with(lambda r, n: httpx.Response(422, text="slot unavailable"))
    with pytest.raises(GHLError) as err:
        g.create_appointment("cal", "c1", datetime(2027, 1, 7, 9, tzinfo=TZ), datetime(2027, 1, 7, 10, tzinfo=TZ), "t")
    assert len(seen) == 1 and err.value.status == 422 and err.value.slot_conflict


def test_401_is_an_outage_not_a_slot_conflict():
    g, _ = client_with(lambda r, n: httpx.Response(401, text="bad token"))
    with pytest.raises(GHLError) as err:
        g.send_sms("c1", "x")
    assert err.value.status == 401 and not err.value.slot_conflict


def test_network_error_retried_then_raised():
    def boom(r, n):
        raise httpx.ConnectError("down")
    g, seen = client_with(boom)
    with pytest.raises(GHLError) as err:
        g.add_tags("c1", ["a"])
    assert len(seen) == 3 and err.value.status == 0
