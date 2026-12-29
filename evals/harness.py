"""Runs tools for scripted calls: the real Receptionist against the in-memory GoHighLevel,
with the clock fixed on Monday 4 January 2027, 9:00 in Paris, so slots are repeatable."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.clients import load_clients
from app.ghl import FakeGHL
from app.tools import CallContext, Receptionist

ROOT = Path(__file__).resolve().parents[1]
FIXED_NOW = datetime(2027, 1, 4, 9, 0, tzinfo=ZoneInfo("Europe/Paris"))
CALLER = "+33612345678"
TRANSFER_RESULT = "Transfert en cours vers l'artisan d'astreinte."


class Harness:
    def __init__(self, client_id: str = "atelier-moreau", fail: set[str] | None = None) -> None:
        self.client = load_clients(ROOT / "clients")[client_id]
        self.crm = FakeGHL(self.client.timezone, fail=fail)
        self.alerts: list[tuple[str, dict[str, Any]]] = []
        self.receptionist = Receptionist(self.crm, lambda k, p: self.alerts.append((k, p)), now=lambda: FIXED_NOW)
        self.ctx = CallContext(call_id="eval-call", caller_phone=CALLER, client=self.client)

    def execute(self, name: str, args: dict[str, Any]) -> str:
        if name == "transferCall":
            return TRANSFER_RESULT
        return self.receptionist.run(name, args, self.ctx)
