"""The receptionist's tools. Defined once, used by the webhook, the Vapi config and the tests.

Each tool returns a short French instruction for the model ("dites au client ..."), so what
the agent says stays tied to what the CRM actually did.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.clients import Client
from app.frtext import normalize_fr_phone, parse_postal_code, spoken_slot, strip_accents
from app.ghl import GHLError
from app.triage import triage

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "triage_issue",
        "description": "Classe le problème du client : danger, urgence, standard ou pas clair. À appeler dès que le client a décrit son problème.",
        "parameters": {
            "type": "object",
            "properties": {"description": {"type": "string", "description": "Le problème, avec les mots du client"}},
            "required": ["description"],
        },
    },
    {
        "name": "check_service_area",
        "description": "Vérifie si le code postal est dans la zone d'intervention de l'artisan.",
        "parameters": {
            "type": "object",
            "properties": {"postal_code": {"type": "string", "description": "Code postal tel que dit par le client, ex. 69003"}},
            "required": ["postal_code"],
        },
    },
    {
        "name": "find_slots",
        "description": "Trouve jusqu'à 3 créneaux libres dans l'agenda. Préférences facultatives : jour et moment.",
        "parameters": {
            "type": "object",
            "properties": {
                "day": {"type": "string", "description": "aujourd'hui, demain, lundi..., ou date AAAA-MM-JJ"},
                "part_of_day": {"type": "string", "enum": ["matin", "apres-midi", "indifferent"]},
            },
        },
    },
    {
        "name": "book_visit",
        "description": "Réserve le créneau choisi dans GoHighLevel et envoie la confirmation par SMS. Seulement après accord du client sur un créneau proposé par find_slots.",
        "parameters": {
            "type": "object",
            "properties": {
                "slot": {"type": "string", "description": "Valeur 'slot' exacte renvoyée par find_slots"},
                "name": {"type": "string", "description": "Nom du client"},
                "postal_code": {"type": "string"},
                "city": {"type": "string"},
                "address": {"type": "string", "description": "Adresse de l'intervention"},
                "issue": {"type": "string", "description": "Résumé du besoin en une phrase"},
                "phone": {"type": "string", "description": "Seulement si le client donne un autre numéro que celui de l'appel"},
            },
            "required": ["slot", "name", "postal_code", "issue"],
        },
    },
    {
        "name": "price_policy",
        "description": "À appeler dès que le client demande un prix, un tarif, un devis chiffré ou une fourchette.",
        "parameters": {
            "type": "object",
            "properties": {"topic": {"type": "string", "description": "Ce dont le client veut connaître le prix"}},
            "required": ["topic"],
        },
    },
]

TRANSFER_SPEC = {
    "name": "transferCall",
    "description": "Transfère l'appel à l'artisan d'astreinte : danger, urgence, ou client qui demande à parler à quelqu'un.",
}


@dataclass
class CallState:
    """What the tools learned during one call, read again by the end-of-call sync."""

    category: str = ""
    postal_code: str = ""
    in_area: bool | None = None
    contact_id: str = ""
    appointment: dict[str, Any] | None = None
    booking_failed: bool = False
    price_asked: bool = False
    after_hours: bool = False
    name: str = ""
    offered: list[str] = field(default_factory=list)


@dataclass
class CallContext:
    call_id: str
    caller_phone: str
    client: Client


class Receptionist:
    def __init__(self, crm: Any, alert: Callable[[str, dict[str, Any]], Any], now: Callable[[], datetime] | None = None) -> None:
        self.crm = crm
        self.alert = alert
        self.now = now or (lambda: datetime.now().astimezone())
        self.calls: dict[str, CallState] = {}

    def state(self, call_id: str) -> CallState:
        return self.calls.setdefault(call_id, CallState())

    def run(self, name: str, args: dict[str, Any], ctx: CallContext) -> str:
        fn = getattr(self, f"_tool_{name}", None)
        if fn is None:
            return f"Outil inconnu : {name}."
        return fn(args, ctx)

    # ---- tools -------------------------------------------------------------

    def _tool_triage_issue(self, args: dict[str, Any], ctx: CallContext) -> str:
        t = triage(str(args.get("description", "")))
        st = self.state(ctx.call_id)
        if t.category != "unclear" and (st.category != "danger"):
            st.category = t.category
        c, now = ctx.client, self.now()
        if t.category in ("danger", "emergency") and c.after_hours_emergencies == "callback" and not c.is_open(now):
            st.after_hours = True
            self.alert("after_hours_emergency", {"client": c.id, "call_id": ctx.call_id, "category": t.category,
                                                 "phone": ctx.caller_phone, "issue": str(args.get("description", ""))})
            opening = spoken_slot(c.next_opening(now))
            safety = ("Donnez d'abord les consignes de sécurité : ne touchez à aucun interrupteur, coupez le gaz ou le "
                      "disjoncteur si c'est sans risque, sortez et appelez le 112. " if t.category == "danger" else
                      "Conseillez de couper l'arrivée d'eau ou le disjoncteur si c'est sans risque. ")
            return (f"Catégorie : {t.category}, hors horaires. {safety}{c.business_name} n'a pas d'astreinte la nuit : "
                    f"ne transférez pas. Prenez le nom, le code postal et l'adresse, et dites que l'artisan rappelle "
                    f"en priorité {opening}. L'équipe est prévenue tout de suite.")
        return f"Catégorie : {t.category}. {t.next_step}"

    def _tool_check_service_area(self, args: dict[str, Any], ctx: CallContext) -> str:
        code = parse_postal_code(str(args.get("postal_code", "")))
        if not code:
            return "Code postal pas compris. Demandez au client de le redire chiffre par chiffre."
        st = self.state(ctx.call_id)
        st.postal_code, st.in_area = code, ctx.client.serves(code)
        if st.in_area:
            return f"{code} est dans la zone ({ctx.client.service_label}). Continuez."
        return (f"{code} est hors zone. Dites poliment que {ctx.client.business_name} n'intervient pas dans ce secteur "
                f"(zone : {ctx.client.service_label}). Ne prenez pas de rendez-vous et ne transférez pas.")

    def _tool_find_slots(self, args: dict[str, Any], ctx: CallContext) -> str:
        c, now = ctx.client, self.now().astimezone(ctx.client.tz)
        start = now + timedelta(hours=2)
        day = _parse_day(str(args.get("day") or ""), now)
        if day:
            start = max(start, day.replace(hour=0, minute=0, second=0, microsecond=0))
        end = (day + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) if day else start + timedelta(days=7)
        try:
            slots = self.crm.free_slots(c.ghl.get("calendar_id", ""), start, end, c.timezone)
        except GHLError as exc:
            self.alert("calendar_unavailable", {"client": c.id, "call_id": ctx.call_id, "error": str(exc)})
            self.state(ctx.call_id).booking_failed = True
            return ("L'agenda ne répond pas. Ne proposez aucun créneau. Prenez le nom et l'adresse, puis dites que "
                    "l'équipe rappelle aujourd'hui pour fixer le rendez-vous.")
        part = strip_accents(str(args.get("part_of_day") or "")).lower()
        if part.startswith("mat"):
            slots = [s for s in slots if s.hour < 12]
        elif part.startswith("apr"):
            slots = [s for s in slots if s.hour >= 12]
        slots = slots[:3]
        if not slots:
            return "Aucun créneau libre pour cette demande. Proposez un autre jour."
        self.state(ctx.call_id).offered = [s.isoformat() for s in slots]
        listed = "; ".join(f"{spoken_slot(s)} (slot={s.isoformat()})" for s in slots)
        return f"Créneaux libres : {listed}. Proposez-en deux au maximum, à l'oral, sans lire les valeurs slot."

    def _tool_book_visit(self, args: dict[str, Any], ctx: CallContext) -> str:
        c, st = ctx.client, self.state(ctx.call_id)
        try:
            start = datetime.fromisoformat(str(args.get("slot", "")))
        except ValueError:
            return "Créneau invalide. Rappelez find_slots et reprenez un créneau de la liste."
        code = parse_postal_code(str(args.get("postal_code", ""))) or st.postal_code
        if code and not c.serves(code):
            return "Hors zone : ne réservez pas. Dites que l'artisan n'intervient pas dans ce secteur."
        phone = normalize_fr_phone(str(args.get("phone") or "")) or normalize_fr_phone(ctx.caller_phone) or ctx.caller_phone
        name = str(args.get("name", "")).strip() or "Client"
        issue = str(args.get("issue", "")).strip()
        st.name = name
        g = c.ghl
        try:
            st.contact_id = self.crm.upsert_contact(name=name, phone=phone, postal_code=code or "", city=str(args.get("city", "")),
                                                    address=str(args.get("address", "")), tags=["appel-ia"])
            appt = self.crm.create_appointment(g.get("calendar_id", ""), st.contact_id, start,
                                               start + timedelta(minutes=c.visit_minutes),
                                               f"{issue[:60]} - {name}", str(args.get("address", "")))
        except GHLError as exc:
            if exc.slot_conflict:
                return "Ce créneau vient d'être pris. Excusez-vous et rappelez find_slots pour proposer un autre horaire."
            st.booking_failed = True
            self.alert("booking_failed", {
                "client": c.id, "call_id": ctx.call_id, "error": str(exc), "name": name, "phone": phone,
                "postal_code": code, "address": args.get("address", ""), "issue": issue, "slot": start.isoformat(),
            })
            return ("La réservation n'a pas pu être enregistrée. Ne confirmez PAS le créneau. Dites que vous avez bien "
                    "noté la demande et que l'équipe rappelle aujourd'hui pour confirmer l'horaire.")
        st.appointment = appt
        sms_note = ""
        try:
            self.crm.add_tags(st.contact_id, ["rdv-ia"])
            self.crm.upsert_opportunity(pipeline_id=g.get("pipeline_id", ""), stage_id=g.get("stages", {}).get("booked", ""),
                                        contact_id=st.contact_id, name=f"{name} - {issue[:40]}")
            if g.get("send_confirmation_sms", True):
                self.crm.send_sms(st.contact_id, confirmation_sms(c, start, issue))
                sms_note = " Un SMS de confirmation part sur son portable."
        except GHLError as exc:
            self.alert("post_booking_step_failed", {"client": c.id, "call_id": ctx.call_id, "error": str(exc),
                                                    "appointment_id": appt.get("id")})
        return f"Rendez-vous enregistré : {spoken_slot(start)}.{sms_note} Confirmez au client en une phrase."

    def _tool_price_policy(self, args: dict[str, Any], ctx: CallContext) -> str:
        self.state(ctx.call_id).price_asked = True
        extra = f" {ctx.client.quote_visit}" if ctx.client.quote_visit else ""
        return ("Ne donnez aucun prix, aucune fourchette et aucun ordre de grandeur, même si le client insiste. Dites que "
                "le tarif dépend de ce que l'artisan verra sur place, et proposez une visite pour un devis précis."
                + extra)


def confirmation_sms(c: Client, start: datetime, issue: str) -> str:
    return (f"{c.business_name} : votre rendez-vous est confirmé le {spoken_slot(start)} ({issue[:50]}). "
            f"Pour le modifier, répondez à ce SMS.")


def _parse_day(text: str, now: datetime) -> datetime | None:
    t = strip_accents(text.lower().strip())
    if not t or t.startswith("indiff"):
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        d = datetime.fromisoformat(t)
        return now.replace(year=d.year, month=d.month, day=d.day)
    if "apres-demain" in t or "apres demain" in t:
        return now + timedelta(days=2)
    if "demain" in t:
        return now + timedelta(days=1)
    if "aujourd" in t:
        return now
    days = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    for i, d in enumerate(days):
        if d in t:
            ahead = (i - now.weekday()) % 7 or 7
            return now + timedelta(days=ahead)
    return None
