"""One JSON file per artisan in clients/. Adding a client = a new file + a Vapi number.

The webhook finds the client for a call from, in order:
1. the assistant's metadata.clientId (set by scripts/build_assistant.py),
2. the Vapi phone number the customer dialled,
3. DEFAULT_CLIENT.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


@dataclass
class Client:
    id: str
    business_name: str
    spoken_name: str
    assistant_name: str
    trades: list[str]
    timezone: str
    emergency_number: str
    service_postal_codes: set[str]
    service_prefixes: tuple[str, ...]
    service_label: str
    open_days: list[int]
    open_start: time
    open_end: time
    visit_minutes: int
    quote_visit: str
    ghl: dict[str, Any]
    after_hours_emergencies: str = "transfer"  # "transfer" to the on-call artisan, or "callback" at opening time
    vapi_phone_numbers: list[str] = field(default_factory=list)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def serves(self, postal_code: str) -> bool:
        return postal_code in self.service_postal_codes or postal_code.startswith(self.service_prefixes or ("\0",))

    def is_open(self, now: datetime) -> bool:
        local = now.astimezone(self.tz)
        return local.weekday() in self.open_days and self.open_start <= local.time() < self.open_end

    def next_opening(self, now: datetime) -> datetime:
        local = now.astimezone(self.tz)
        for days in range(0, 8):
            day = (local + timedelta(days=days)).replace(hour=self.open_start.hour, minute=self.open_start.minute,
                                                       second=0, microsecond=0)
            if day.weekday() in self.open_days and day > local:
                return day
        return local

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Client:
        area, hours = d["service_area"], d["opening_hours"]
        return cls(
            id=d["id"],
            business_name=d["business_name"],
            spoken_name=d.get("spoken_name", d["business_name"]),
            assistant_name=d.get("assistant_name", "Léa"),
            trades=d.get("trades", []),
            timezone=d.get("timezone", "Europe/Paris"),
            emergency_number=d["emergency_number"],
            service_postal_codes=set(area.get("postal_codes", [])),
            service_prefixes=tuple(area.get("postal_prefixes", [])),
            service_label=area.get("label", ""),
            open_days=hours.get("days", [0, 1, 2, 3, 4]),
            open_start=time.fromisoformat(hours.get("start", "08:00")),
            open_end=time.fromisoformat(hours.get("end", "18:00")),
            visit_minutes=int(d.get("visit_minutes", 60)),
            quote_visit=d.get("quote_visit", ""),
            ghl=d.get("ghl", {}),
            after_hours_emergencies=d.get("after_hours_emergencies", "transfer"),
            vapi_phone_numbers=d.get("vapi_phone_numbers", []),
        )


def load_clients(directory: Path) -> dict[str, Client]:
    out = {}
    for path in sorted(Path(directory).glob("*.json")):
        c = Client.from_dict(json.loads(path.read_text(encoding="utf-8")))
        out[c.id] = c
    return out


def resolve(clients: dict[str, Client], message: dict[str, Any], default_id: str) -> Client:
    call = message.get("call") or {}
    assistant = message.get("assistant") or call.get("assistant") or {}
    cid = (assistant.get("metadata") or {}).get("clientId")
    if cid in clients:
        return clients[cid]
    dialled = ((message.get("phoneNumber") or call.get("phoneNumber") or {}).get("number")) or ""
    for c in clients.values():
        if dialled and dialled in c.vapi_phone_numbers:
            return c
    if default_id in clients:
        return clients[default_id]
    raise LookupError("no client config matches this call")
