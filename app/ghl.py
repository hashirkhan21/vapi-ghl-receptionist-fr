"""GoHighLevel API v2 client, and an in-memory fake with the same methods for tests and demos.

Endpoints used (base https://services.leadconnectorhq.com, Private Integration token):
  POST /contacts/upsert                      contact by phone, with postal code, city, tags
  POST /contacts/{id}/tags                   tags (appel-ia, urgence, devis, hors-zone, ...)
  POST /contacts/{id}/notes                  call summary + transcript
  GET  /calendars/{id}/free-slots            open slots (Version 2021-04-15)
  POST /calendars/events/appointments        the booking (Version 2021-04-15)
  POST /opportunities/upsert                 pipeline stage per call outcome
  POST /conversations/messages               SMS (confirmation, missed-call text-back)

The real client is tested against a mocked HTTP transport, not a live sub-account yet.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

BASE = "https://services.leadconnectorhq.com"
CAL_VERSION = "2021-04-15"
API_VERSION = "2021-07-28"


class GHLError(Exception):
    """GoHighLevel did not accept the request after retries. status is the last HTTP status (0 = no answer)."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status

    @property
    def slot_conflict(self) -> bool:
        """400/409/422 on a booking: the slot is gone or the request was refused, not an outage."""
        return self.status in (400, 409, 422)


class GHLClient:
    def __init__(self, token: str, location_id: str, client: httpx.Client | None = None,
                 attempts: int = 3, backoff: float = 0.6) -> None:
        self.token, self.location_id = token, location_id
        self.http = client or httpx.Client(timeout=10)
        self.attempts, self.backoff = attempts, backoff

    def _req(self, method: str, path: str, body: dict | None = None, query: dict | None = None,
             version: str = API_VERSION) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.token}", "Version": version, "Accept": "application/json"}
        last, status = "", 0
        for attempt in range(self.attempts):
            try:
                resp = self.http.request(method, BASE + path, headers=headers, json=body, params=query)
            except httpx.TransportError as exc:
                last = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code < 300:
                    return resp.json() if resp.content else {}
                last, status = f"HTTP {resp.status_code}: {resp.text[:200]}", resp.status_code
                if resp.status_code not in (408, 429) and resp.status_code < 500:
                    break  # a 4xx other than rate limit will not fix itself
            if attempt + 1 < self.attempts:
                time.sleep(self.backoff * (2 ** attempt))
        raise GHLError(f"{method} {path} failed: {last}", status)

    def upsert_contact(self, *, name: str, phone: str, postal_code: str = "", city: str = "", address: str = "",
                       tags: list[str] | None = None) -> str:
        first, _, last = name.strip().partition(" ")
        data = self._req("POST", "/contacts/upsert", {
            "locationId": self.location_id, "firstName": first, "lastName": last, "name": name.strip(),
            "phone": phone, "postalCode": postal_code, "city": city, "address1": address,
            "tags": tags or [], "source": "Réceptionniste IA",
        })
        return (data.get("contact") or {}).get("id", "")

    def add_tags(self, contact_id: str, tags: list[str]) -> None:
        self._req("POST", f"/contacts/{contact_id}/tags", {"tags": tags})

    def add_note(self, contact_id: str, body: str) -> None:
        self._req("POST", f"/contacts/{contact_id}/notes", {"body": body})

    def free_slots(self, calendar_id: str, start: datetime, end: datetime, tz: str) -> list[datetime]:
        data = self._req("GET", f"/calendars/{calendar_id}/free-slots", query={
            "startDate": int(start.timestamp() * 1000), "endDate": int(end.timestamp() * 1000), "timezone": tz,
        }, version=CAL_VERSION)
        out: list[datetime] = []
        for val in data.values():
            if isinstance(val, dict) and "slots" in val:
                out += [datetime.fromisoformat(s) for s in val["slots"]]
        return sorted(s for s in out if start <= s < end)

    def create_appointment(self, calendar_id: str, contact_id: str, start: datetime, end: datetime, title: str,
                           address: str = "") -> dict[str, Any]:
        return self._req("POST", "/calendars/events/appointments", {
            "calendarId": calendar_id, "locationId": self.location_id, "contactId": contact_id,
            "startTime": start.isoformat(), "endTime": end.isoformat(), "title": title, "address": address,
            "appointmentStatus": "confirmed",
        }, version=CAL_VERSION)

    def upsert_opportunity(self, *, pipeline_id: str, stage_id: str, contact_id: str, name: str) -> None:
        self._req("POST", "/opportunities/upsert", {
            "locationId": self.location_id, "pipelineId": pipeline_id, "pipelineStageId": stage_id,
            "contactId": contact_id, "name": name, "status": "open",
        })

    def send_sms(self, contact_id: str, text: str) -> None:
        self._req("POST", "/conversations/messages", {"type": "SMS", "contactId": contact_id, "message": text})


class FakeGHL:
    """In-memory sub-account: 1 h slots from 8 h to 17 h, Monday to Friday. `fail` makes the named methods raise."""

    def __init__(self, tz: str = "Europe/Paris", fail: set[str] | None = None) -> None:
        self.tz = ZoneInfo(tz)
        self.contacts: dict[str, dict[str, Any]] = {}
        self.appointments: list[dict[str, Any]] = []
        self.notes: list[dict[str, str]] = []
        self.opportunities: dict[str, dict[str, str]] = {}
        self.sms: list[dict[str, str]] = []
        self.fail = set(fail or ())

    def _check(self, name: str) -> None:
        if name in self.fail:
            raise GHLError(f"{name} failed: HTTP 503: simulated outage", 503)

    def _by_phone(self, phone: str) -> str | None:
        return next((cid for cid, c in self.contacts.items() if c["phone"] == phone), None)

    def upsert_contact(self, *, name, phone, postal_code="", city="", address="", tags=None):
        self._check("upsert_contact")
        cid = self._by_phone(phone) or f"contact-{len(self.contacts) + 1}"
        c = self.contacts.setdefault(cid, {"id": cid, "phone": phone, "tags": set()})
        for k, v in (("name", name), ("postalCode", postal_code), ("city", city), ("address1", address)):
            if v:
                c[k] = v
        c["tags"].update(tags or [])
        return cid

    def add_tags(self, contact_id, tags):
        self._check("add_tags")
        self.contacts[contact_id]["tags"].update(tags)

    def add_note(self, contact_id, body):
        self._check("add_note")
        self.notes.append({"contactId": contact_id, "body": body})

    def free_slots(self, calendar_id, start, end, tz):
        self._check("free_slots")
        taken = {a["startTime"] for a in self.appointments}
        out, day = [], start.astimezone(self.tz).replace(hour=0, minute=0, second=0, microsecond=0)
        while day < end:
            if day.weekday() < 5:
                for h in range(8, 17):
                    s = day.replace(hour=h)
                    if start <= s < end and s.isoformat() not in taken:
                        out.append(s)
            day += timedelta(days=1)
        return out

    def create_appointment(self, calendar_id, contact_id, start, end, title, address=""):
        self._check("create_appointment")
        if start.isoformat() in {a["startTime"] for a in self.appointments}:
            raise GHLError("create_appointment failed: HTTP 422: slot no longer available", 422)
        appt = {"id": f"appt-{len(self.appointments) + 1}", "contactId": contact_id, "calendarId": calendar_id,
                "startTime": start.isoformat(), "endTime": end.isoformat(), "title": title, "address": address}
        self.appointments.append(appt)
        return appt

    def upsert_opportunity(self, *, pipeline_id, stage_id, contact_id, name):
        self._check("upsert_opportunity")
        self.opportunities[contact_id] = {"pipelineId": pipeline_id, "stageId": stage_id, "name": name}

    def send_sms(self, contact_id, text):
        self._check("send_sms")
        self.sms.append({"contactId": contact_id, "message": text})
