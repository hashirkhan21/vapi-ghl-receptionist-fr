"""Vapi server URL endpoint, one for every artisan.

Vapi POSTs every server message to one URL as {"message": {...}}:
- tool-calls: run the tool for the right artisan, answer {"results": [{"toolCallId", "result"}]}
- end-of-call-report: push the call into GoHighLevel (crm_sync), once per call id
- anything else (status-update, transcript, ...): 200 with an empty body
"""

from __future__ import annotations

import hmac
import json
import logging
from functools import partial
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

from app import alerts
from app.clients import Client, load_clients, resolve
from app.config import Settings
from app.crm_sync import CallLog, sync_call
from app.ghl import FakeGHL, GHLClient
from app.tools import CallContext, CallState, Receptionist

log = logging.getLogger(__name__)


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _tool_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    calls = message.get("toolCallList")
    if calls is None:  # older payload shape
        calls = [t.get("toolCall", {}) for t in message.get("toolWithToolCallList") or []]
    return calls or []


def _context(message: dict[str, Any], client: Client) -> CallContext:
    call = message.get("call") or {}
    caller = (call.get("customer") or message.get("customer") or {}).get("number") or ""
    return CallContext(call_id=call.get("id") or "", caller_phone=caller, client=client)


class App:
    """Holds one CRM connection and one receptionist per artisan."""

    def __init__(self, settings: Settings, crm_factory=None, now=None) -> None:
        self.settings = settings
        self.clients = load_clients(settings.clients_dir)
        self.alert = partial(_alert, settings)
        factory = crm_factory or (lambda c: GHLClient(settings.ghl_token, c.ghl.get("location_id", ""))
                                  if settings.ghl_token else FakeGHL(c.timezone))
        self.receptionists = {cid: Receptionist(factory(c), self.alert, now=now) for cid, c in self.clients.items()}
        self.call_log = CallLog(settings.call_log_path)

    def client_for(self, message: dict[str, Any]) -> Client:
        return resolve(self.clients, message, self.settings.default_client)

    def tool_calls(self, message: dict[str, Any]) -> dict[str, Any]:
        client = self.client_for(message)
        ctx, r = _context(message, client), self.receptionists[client.id]
        results = []
        for call in _tool_calls(message):
            fn = call.get("function") or {}
            name = fn.get("name") or call.get("name") or ""
            args = _parse_arguments(fn.get("arguments", call.get("arguments")))
            results.append({"toolCallId": call.get("id", ""), "result": r.run(name, args, ctx)})
        return {"results": results}

    def end_of_call(self, message: dict[str, Any]) -> dict[str, Any]:
        client = self.client_for(message)
        r = self.receptionists[client.id]
        call_id = (message.get("call") or {}).get("id") or ""
        state = r.calls.pop(call_id, None) or CallState()
        return sync_call(message, client, state, r.crm, self.call_log, self.alert)


def _alert(settings: Settings, kind: str, payload: dict[str, Any]) -> bool:
    return alerts.alert(kind, payload, n8n_url=settings.n8n_alert_url, queue_path=settings.fallback_queue_path)


def create_app(settings: Settings | None = None, crm_factory=None, now=None) -> FastAPI:
    settings = settings or Settings.from_env()
    core = App(settings, crm_factory, now)
    api = FastAPI(title="Réceptionniste IA artisans - webhook Vapi")
    api.state.core = core

    def check_secret(x_vapi_secret: str | None, authorization: str | None) -> None:
        if not settings.vapi_secret:
            return
        supplied = x_vapi_secret or ""
        if not supplied and authorization and authorization.lower().startswith("bearer "):
            supplied = authorization[7:]
        if not hmac.compare_digest(supplied, settings.vapi_secret):
            raise HTTPException(status_code=401, detail="bad secret")

    @api.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "clients": sorted(core.clients), "crm": "ghl" if settings.ghl_token else "fake"}

    @api.post("/vapi/webhook")
    async def webhook(
        request: Request,
        x_vapi_secret: str | None = Header(default=None),
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        check_secret(x_vapi_secret, authorization)
        try:
            body = await request.json()
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="invalid JSON")
        message = (body or {}).get("message") or {}
        kind = message.get("type")
        try:
            if kind == "tool-calls":
                return core.tool_calls(message)
            if kind == "end-of-call-report":
                return core.end_of_call(message)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return {}

    return api


app = create_app()
