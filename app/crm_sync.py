"""After the call: Vapi's end-of-call-report goes into GoHighLevel.

For every call we upsert the contact by phone number, add tags, write a note with the
summary, transcript and recording link, and move the opportunity to the stage that
matches what happened. A caller who hung up before giving anything gets the
missed-call text-back SMS. Reports are processed once per call id (Vapi can resend).
If GoHighLevel fails, the agency gets an n8n alert and the report waits in a retry queue.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.clients import Client
from app.frtext import normalize_fr_phone
from app.ghl import GHLError
from app.tools import CallState

TRANSFER_REASONS = {"assistant-forwarded-call", "call.in-progress.twilio-completed-call"}
SHORT_CALL_SECONDS = 20

STAGE_BY_OUTCOME = {
    "emergency_transferred": "emergency",
    "transferred": "new",
    "after_hours_callback": "to_confirm",
    "booked": "booked",
    "out_of_area": "out_of_area",
    "to_confirm": "to_confirm",
    "missed": "to_confirm",
    "info_only": "new",
}
TAGS_BY_OUTCOME = {
    "emergency_transferred": ["urgence", "transfere-artisan"],
    "transferred": ["transfere-artisan"],
    "after_hours_callback": ["urgence", "rappel-ouverture"],
    "booked": ["rdv-ia"],
    "out_of_area": ["hors-zone"],
    "to_confirm": ["a-rappeler"],
    "missed": ["appel-manque", "a-rappeler"],
    "info_only": ["renseignement"],
}

OUTCOME_LABEL = {
    "emergency_transferred": "urgence transférée",
    "transferred": "transféré à l'artisan",
    "after_hours_callback": "urgence hors horaires, rappel à l'ouverture",
    "booked": "rendez-vous pris",
    "out_of_area": "hors zone",
    "to_confirm": "à rappeler pour confirmer",
    "missed": "appel interrompu",
    "info_only": "renseignement",
}
CATEGORY_TAG = {"danger": "danger", "emergency": "urgence", "standard": "devis-intervention"}

MISSED_CALL_SMS = ("{business} : désolé, nous n'avons pas pu finir votre appel. Répondez à ce SMS avec votre besoin "
                   "et votre code postal, ou rappelez-nous, nous revenons vers vous rapidement.")


def flatten_report(message: dict[str, Any]) -> dict[str, Any]:
    call = message.get("call") or {}
    analysis = message.get("analysis") or {}
    artifact = message.get("artifact") or {}
    messages = artifact.get("messages") or message.get("messages") or []
    transferred = any(
        (tc.get("function") or {}).get("name") == "transferCall"
        for m in messages for tc in (m.get("toolCalls") or [])
    ) or message.get("endedReason") in TRANSFER_REASONS
    return {
        "call_id": call.get("id") or message.get("callId") or "",
        "caller": ((call.get("customer") or message.get("customer") or {}).get("number")) or "",
        "ended_reason": message.get("endedReason", ""),
        "duration_seconds": round(float(message.get("durationSeconds") or 0)),
        "summary": analysis.get("summary") or message.get("summary") or "",
        "transcript": artifact.get("transcript") or message.get("transcript") or "",
        "recording_url": artifact.get("recordingUrl") or message.get("recordingUrl") or "",
        "transferred": transferred,
    }


def outcome(record: dict[str, Any], state: CallState) -> str:
    if record["transferred"]:
        return "emergency_transferred" if state.category in ("danger", "emergency") else "transferred"
    if state.appointment:
        return "booked"
    if state.after_hours:
        return "after_hours_callback"
    if state.in_area is False:
        return "out_of_area"
    if state.booking_failed:
        return "to_confirm"
    if record["duration_seconds"] < SHORT_CALL_SECONDS and not state.category:
        return "missed"
    return "info_only"


def note_body(record: dict[str, Any], state: CallState, result: str) -> str:
    lines = [f"Appel IA - {OUTCOME_LABEL[result]} ({record['duration_seconds']} s)"]
    if state.category:
        lines.append(f"Catégorie : {state.category}")
    if state.postal_code:
        lines.append(f"Code postal : {state.postal_code} ({'dans la zone' if state.in_area else 'hors zone'})")
    if state.price_asked:
        lines.append("Le client a demandé un prix : aucun prix donné, visite de devis proposée.")
    if record["summary"]:
        lines += ["", "Résumé :", record["summary"]]
    if record["recording_url"]:
        lines += ["", f"Enregistrement : {record['recording_url']}"]
    if record["transcript"]:
        lines += ["", "Transcription :", record["transcript"]]
    return "\n".join(lines)


class CallLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def seen(self, call_id: str) -> bool:
        if not call_id or not self.path.exists():
            return False
        with self.path.open(encoding="utf-8") as fh:
            return any(json.loads(line).get("call_id") == call_id for line in fh if line.strip())

    def append(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def sync_call(message: dict[str, Any], client: Client, state: CallState, crm: Any, log: CallLog,
              alert: Callable[[str, dict[str, Any]], Any]) -> dict[str, Any]:
    record = flatten_report(message)
    if log.seen(record["call_id"]):
        return {"status": "duplicate", "call_id": record["call_id"]}
    result = outcome(record, state)
    record.update(client=client.id, outcome=result, category=state.category, postal_code=state.postal_code)
    g = client.ghl
    phone = normalize_fr_phone(record["caller"]) or record["caller"]
    try:
        cid = state.contact_id or crm.upsert_contact(name=state.name or "Appelant", phone=phone,
                                                     postal_code=state.postal_code, tags=["appel-ia"])
        tags = {"appel-ia", *TAGS_BY_OUTCOME[result]} | ({CATEGORY_TAG[state.category]} if state.category in CATEGORY_TAG else set())
        crm.add_tags(cid, sorted(tags))
        crm.add_note(cid, note_body(record, state, result))
        if result != "booked":  # booked calls already moved the opportunity during the call
            crm.upsert_opportunity(pipeline_id=g.get("pipeline_id", ""), stage_id=g.get("stages", {}).get(STAGE_BY_OUTCOME[result], ""),
                                   contact_id=cid, name=f"{state.name or phone} - {OUTCOME_LABEL[result]}")
        if result == "missed":
            crm.send_sms(cid, MISSED_CALL_SMS.format(business=client.business_name))
        record["crm"] = "synced"
    except GHLError as exc:
        record["crm"] = "failed"
        alert("call_log_failed", {"client": client.id, "call_id": record["call_id"], "error": str(exc),
                                  "caller": phone, "outcome": result, "summary": record["summary"]})
    log.append(record)
    return {"status": record["crm"], "outcome": result, "call_id": record["call_id"]}
